"""
Gemini API client module.
"""
import asyncio
import logging
import re
from typing import AsyncGenerator

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

DEFAULT_LLM_MODEL = "gemini-3.5-flash-lite"
FALLBACK_LLM_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
]
DEFAULT_EMBEDDING_MODEL = "gemini-embedding-2"
FALLBACK_EMBEDDING_MODELS = [
    "gemini-embedding-2",
    "gemini-embedding-2-preview",
    "gemini-embedding-001",
]

_DEPRECATED_MODELS = {
    "gemini-2.0-flash",
    "gemini-1.5-flash",
    "gemini-1.5-pro",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "text-embedding-004",
}


def is_retryable_llm_error(e: Exception) -> bool:
    """Classify whether an exception represents a transient failure that can be retried (Phase 5.3)."""
    if isinstance(e, (asyncio.TimeoutError, TimeoutError)):
        return True

    err_str = str(e).lower()

    # Deterministic non-retryable errors
    non_retryable_indicators = [
        "400",
        "invalid_argument",
        "401",
        "unauthenticated",
        "403",
        "permission_denied",
        "safety",
        "blocked",
        "harm_category",
        "content_filter",
    ]
    if any(ind in err_str for ind in non_retryable_indicators):
        return False

    # Transient retryable errors
    retryable_indicators = [
        "429",
        "resource_exhausted",
        "quota",
        "500",
        "internal",
        "502",
        "bad gateway",
        "503",
        "unavailable",
        "504",
        "deadline_exceeded",
        "connection",
        "remotedisconnected",
        "connection reset",
    ]
    if any(ind in err_str for ind in retryable_indicators):
        return True

    # Default: do not retry unknown client-side errors
    return False


class GeminiClient:
    """Async client for interacting with the Gemini API."""

    def __init__(self, api_key: str, model_name: str = DEFAULT_LLM_MODEL):
        """Initialize the Gemini client."""
        self.api_key = api_key
        # Automatically upgrade deprecated model requests
        if model_name in _DEPRECATED_MODELS:
            self.model_name = DEFAULT_LLM_MODEL
        else:
            self.model_name = model_name or DEFAULT_LLM_MODEL
        self.client = genai.Client(api_key=self.api_key)

    def _get_generation_models(self) -> list[str]:
        """Return priority list of models to try for generation."""
        models = [self.model_name]
        for m in FALLBACK_LLM_MODELS:
            if m not in models and m not in _DEPRECATED_MODELS:
                models.append(m)
        return models

    def _get_embedding_models(self, requested_model: str) -> list[str]:
        """Return priority list of models to try for embedding."""
        models = [requested_model]
        for m in FALLBACK_EMBEDDING_MODELS:
            if m not in models:
                models.append(m)
        return models

    async def generate(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.3,
        max_output_tokens: int = 1024,
    ) -> str:
        """Generate text from a prompt with retries, model fallback, and exponential backoff."""
        config = types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        if system_instruction:
            config.system_instruction = system_instruction

        models_to_try = self._get_generation_models()
        last_exception = None
        attempt_errors: list[str] = []
        quota_errors: list[str] = []

        for model in models_to_try:
            if model in _DEPRECATED_MODELS:
                continue
            retries = 2
            for attempt in range(retries):
                try:
                    response = await asyncio.wait_for(
                        self.client.aio.models.generate_content(
                            model=model,
                            contents=prompt,
                            config=config,
                        ),
                        timeout=25.0,
                    )
                    # If fallback worked, remember it
                    if model != self.model_name:
                        logger.info("Successfully used fallback model: %s", model)
                        self.model_name = model
                    return response.text or ""
                except Exception as e:
                    last_exception = e
                    err_str = str(e)
                    attempt_errors.append(f"{model}: {err_str}")
                    
                    is_quota = "429" in err_str or "resource_exhausted" in err_str.lower() or "quota" in err_str.lower()
                    if is_quota:
                        quota_errors.append(model)
                        logger.warning("Quota reached for %s, switching to next model...", model)
                        break  # Immediately switch to next candidate model without waiting

                    is_model_unavail = "not found" in err_str.lower() or "not available" in err_str.lower() or "404" in err_str
                    logger.warning(
                        "Error generating content with %s (attempt %d/%d): %s",
                        model,
                        attempt + 1,
                        retries,
                        e,
                    )
                    if is_model_unavail:
                        # Extract any recommended model from Google's error message
                        if "use" in err_str:
                            rec_match = re.search(r"models/(gemini-[\w\.-]+)", err_str.split("use")[-1])
                            if rec_match:
                                rec_model = rec_match.group(1)
                                if rec_model not in models_to_try and rec_model not in _DEPRECATED_MODELS:
                                    logger.info("Found recommended model in API error: %s", rec_model)
                                    models_to_try.append(rec_model)
                        # Break retry loop immediately and try next model
                        break

                    if not is_retryable_llm_error(e):
                        logger.warning(
                            "Deterministic non-retryable error with %s: %s",
                            model,
                            e,
                        )
                        break

                    if attempt < retries - 1:
                        await asyncio.sleep(2 ** attempt)

        if quota_errors and len(quota_errors) >= len([m for m in models_to_try if m not in _DEPRECATED_MODELS]):
            raise RuntimeError("Google Gemini API request limit reached for all candidate models on this free-tier API key. Please retry in 30 seconds.")

        if last_exception:
            raise RuntimeError(f"All candidate LLM models failed: {'; '.join(attempt_errors)}")
        return ""

    async def generate_stream(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.3,
        max_output_tokens: int = 1024,
    ) -> AsyncGenerator[str, None]:
        """Generate text stream from a prompt with retries and exponential backoff.

        Gemini can break off in the middle of an answer, and the next attempt
        starts again from the beginning. So the text of an attempt is held back
        until the attempt is complete. Until then only empty strings are sent, so
        that the caller can notice when the visitor has left.
        """
        config = types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        if system_instruction:
            config.system_instruction = system_instruction

        models_to_try = self._get_generation_models()
        last_exception = None

        for model in models_to_try:
            if model in _DEPRECATED_MODELS:
                continue
            retries = 2
            for attempt in range(retries):
                try:
                    response = await self.client.aio.models.generate_content_stream(
                        model=model,
                        contents=prompt,
                        config=config,
                    )
                    parts: list[str] = []
                    async for chunk in response:
                        if chunk.text:
                            parts.append(chunk.text)
                            yield ""
                    for part in parts:
                        yield part
                    if model != self.model_name:
                        self.model_name = model
                    return
                except Exception as e:
                    last_exception = e
                    err_str = str(e)
                    is_model_unavail = "not found" in err_str.lower() or "not available" in err_str.lower() or "404" in err_str
                    logger.warning(
                        "Error generating content stream with %s (attempt %d/%d): %s",
                        model,
                        attempt + 1,
                        retries,
                        e,
                    )
                    if is_model_unavail:
                        break
                    if not is_retryable_llm_error(e):
                        logger.warning("Deterministic non-retryable error with stream model %s: %s", model, e)
                        break
                    if attempt < retries - 1:
                        await asyncio.sleep(2 ** attempt)

        if last_exception:
            try:
                full_text = await self.generate(
                    prompt=prompt,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                )
                if full_text:
                    yield full_text
                    return
            except Exception as fe:
                logger.warning("Fallback generate also failed: %s", fe)
            raise last_exception

    async def embed(
        self, texts: list[str], model: str = DEFAULT_EMBEDDING_MODEL, fallback: bool = True
    ) -> list[list[float]]:
        """Generate embeddings for a list of texts, by default with model fallback."""
        models_to_try = self._get_embedding_models(model) if fallback else [model]
        last_exception = None

        for emb_model in models_to_try:
            retries = 2
            for attempt in range(retries):
                try:
                    config = types.EmbedContentConfig(output_dimensionality=768)
                    contents = [
                        types.Content(parts=[types.Part.from_text(text=t)])
                        for t in texts
                    ]
                    response = await self.client.aio.models.embed_content(
                        model=emb_model,
                        contents=contents,
                        config=config,
                    )
                    return [embedding.values for embedding in response.embeddings]
                except Exception as e:
                    last_exception = e
                    err_str = str(e)
                    is_model_unavail = "not found" in err_str.lower() or "not available" in err_str.lower() or "404" in err_str
                    logger.warning(
                        "Error generating embeddings with %s (attempt %d/%d): %s",
                        emb_model,
                        attempt + 1,
                        retries,
                        e,
                    )
                    if is_model_unavail:
                        break
                    if not is_retryable_llm_error(e):
                        logger.warning("Deterministic non-retryable error with embedding model %s: %s", emb_model, e)
                        break
                    if attempt < retries - 1:
                        await asyncio.sleep(2 ** attempt)

        if last_exception:
            raise last_exception
        return []


# Lazy singleton
_client_instance = None


def get_gemini_client(
    api_key: str, model_name: str = DEFAULT_LLM_MODEL
) -> GeminiClient:
    """Get or create the singleton GeminiClient instance."""
    global _client_instance
    target_model = DEFAULT_LLM_MODEL if model_name in _DEPRECATED_MODELS else (model_name or DEFAULT_LLM_MODEL)
    if _client_instance is None or _client_instance.model_name in _DEPRECATED_MODELS:
        _client_instance = GeminiClient(api_key=api_key, model_name=target_model)
    return _client_instance
