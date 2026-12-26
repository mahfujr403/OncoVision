"""Gemini can break off in the middle of an answer. The visitor must get one whole answer, not a piece and then the whole."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.llm.client import GeminiClient

BUSY = RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
WHOLE = ["Lung adenocarcinoma ", "forms glands."]


def answer_from(attempts: list[list], direct: str = "") -> str:
    """Join everything the client streams. An exception in an attempt breaks it off there."""

    async def stream(parts):
        for part in parts:
            if isinstance(part, Exception):
                raise part
            yield SimpleNamespace(text=part)

    client = GeminiClient(api_key="test")
    client.client = MagicMock()
    models = client.client.aio.models
    models.generate_content_stream = AsyncMock(side_effect=[stream(parts) for parts in attempts])
    client.generate = AsyncMock(return_value=direct)

    async def collect():
        return "".join([part async for part in client.generate_stream("question")])

    with patch("app.llm.client.asyncio.sleep", AsyncMock()):
        return asyncio.run(collect())


def test_an_unbroken_answer_is_complete():
    assert answer_from([WHOLE]) == "".join(WHOLE)


@pytest.mark.parametrize("broken_attempts", [1, 2, 3])
def test_a_broken_answer_is_not_followed_by_a_second_copy(broken_attempts):
    """The third attempt uses the next model."""
    attempts = [["Lung adenocarcinoma ", BUSY]] * broken_attempts + [WHOLE]
    assert answer_from(attempts) == "".join(WHOLE)


def test_the_last_resort_answer_is_not_added_to_a_piece():
    refused = RuntimeError("403 PERMISSION_DENIED")
    attempts = [["Lung ", refused]] * 6
    assert answer_from(attempts, direct="".join(WHOLE)) == "".join(WHOLE)


def test_the_caller_can_stop_while_gemini_is_still_writing():
    """The caller checks after every item whether the visitor has left."""
    written = []

    async def stream():
        for part in WHOLE:
            written.append(part)
            yield SimpleNamespace(text=part)

    client = GeminiClient(api_key="test")
    client.client = MagicMock()
    client.client.aio.models.generate_content_stream = AsyncMock(return_value=stream())

    async def first_item():
        answer = client.generate_stream("question")
        await anext(answer)
        await answer.aclose()

    asyncio.run(first_item())
    assert written == WHOLE[:1]
