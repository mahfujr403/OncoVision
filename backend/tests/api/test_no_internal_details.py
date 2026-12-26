"""Visitors must never receive error text or details from inside the server."""

import asyncio
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core.settings import get_settings
from app.database.session import get_db
from app.dependencies.auth import get_current_active_user, get_current_user
from app.main import app
from app.ml.downloader.huggingface_downloader import HuggingFaceDownloader
from app.ml.exceptions import ChecksumVerificationError, ModelDownloadError, ModelManifestError
from app.ml.registry.manifest_loader import load_manifest, load_manifest_file
from app.ml.runtime.exceptions import ModelLoadError
from app.ml.runtime.loader import ModelLoader
from app.models.enums import UserRole
from app.models.prediction_history import PredictionHistoryRecord
from app.rag.classifier import QueryDomain, QueryIntent, QueryScope
from app.rag.ingestion import IngestionStats
from app.rag.retriever import RetrievedContext
from tests.admin.doubles import make_user

API = "/api/v1"
SECRET = "db.internal:5432 /srv/app/secret.py"
STREAM = "app.services.chat_service.GroundedRAGGenerator.generate_grounded_stream"
ANSWER = "app.services.chat_service.GroundedRAGGenerator.generate_grounded_answer"

# Every address that answers without a sign-in, and why it may. A new public
# address makes `test_every_public_endpoint_was_reviewed` fail until it is
# added here, so nobody can open one by accident.
REVIEWED_PUBLIC_ENDPOINTS = {
    ("GET", "/"): "name, version and the health address",
    ("GET", f"{API}/health"): "health state only",
    ("GET", f"{API}/health/ready"): "health state only",
    ("POST", f"{API}/auth/register"): "needed before a sign-in",
    ("POST", f"{API}/auth/login"): "needed before a sign-in",
    ("POST", f"{API}/auth/refresh"): "needs a refresh token",
    ("POST", f"{API}/auth/logout"): "needs a refresh token",
}


@pytest.fixture
def sign_in():
    def _sign_in(role: UserRole = UserRole.USER) -> TestClient:
        user = make_user(role=role)
        app.dependency_overrides[get_current_active_user] = lambda: user
        return TestClient(app, raise_server_exceptions=False)

    app.dependency_overrides[get_db] = lambda: AsyncMock()
    yield _sign_in
    app.dependency_overrides.clear()


def _needs_sign_in(dependant) -> bool:
    return any(
        dependency.call is get_current_user or _needs_sign_in(dependency)
        for dependency in dependant.dependencies
    )


def test_every_public_endpoint_was_reviewed():
    public = {
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute) and not _needs_sign_in(route.dependant)
        for method in route.methods
    }
    assert public == set(REVIEWED_PUBLIC_ENDPOINTS)


def test_the_first_page_does_not_name_the_environment():
    assert "environment" not in TestClient(app).get("/").json()["data"]


@pytest.mark.parametrize("failure", [None, RuntimeError(SECRET)])
def test_readiness_gives_only_the_state(failure):
    parts = {"database": "connected", "pgvector": "unavailable"}
    with patch("app.api.v1.health.check_readiness", AsyncMock(return_value=parts, side_effect=failure)):
        answer = TestClient(app).get(f"{API}/health/ready")
    assert answer.status_code == (503 if failure else 200)
    assert answer.json()["data"] == (None if failure else {"status": "ready"})
    assert SECRET not in answer.text


def test_the_ingestion_summary_hides_what_the_error_list_hides(sign_in, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_INGESTION_ENDPOINT_ENABLED", True)
    address = "postgresql://owner:hidden@db.internal/main"
    stats = IngestionStats(dry_run=True, errors=[f"Failed: {address}"])
    with patch(
        "app.api.v1.admin.knowledge.DocumentIngestionPipeline.ingest_corpus",
        AsyncMock(return_value=stats),
    ):
        answer = sign_in(UserRole.ADMIN).post(f"{API}/admin/knowledge/ingest", json={"dry_run": True})
    assert "Errors (1)" in answer.json()["data"]["summary"]
    assert address not in answer.text


@pytest.mark.parametrize("path", ["/system", "/system/runtime", "/system/models/status"])
def test_system_details_are_for_administrators(sign_in, path):
    assert sign_in().get(f"{API}{path}").status_code == 403
    assert sign_in(UserRole.ADMIN).get(f"{API}{path}").status_code == 200


def test_every_signed_in_user_can_compare_the_models(sign_in):
    assert sign_in().get(f"{API}/system/models").status_code == 200


@pytest.mark.parametrize("kind", ["knowledge", "prediction"])
def test_a_failed_answer_hides_the_cause_and_logs_it(sign_in, kind, caplog):
    scope = QueryScope(
        domain=QueryDomain.GENERAL_ONCOLOGY, intent=QueryIntent.HISTOPATHOLOGY, confidence=1.0
    )
    case = uuid.uuid4()
    found = MagicMock()
    found.scalar_one_or_none.return_value = PredictionHistoryRecord(
        id=case, predicted_class="lung_adenocarcinoma", confidence=0.99, agreement_ratio=1.0
    )
    found.scalars.return_value.all.return_value = []
    database = AsyncMock()
    database.execute.return_value = found
    client = sign_in()
    app.dependency_overrides[get_db] = lambda: database

    from sse_starlette.sse import AppStatus

    AppStatus.should_exit_event = None
    path = "knowledge" if kind == "knowledge" else f"prediction/{case}"
    with (
        patch("app.services.chat_service.ChatService._check_rate_limit", AsyncMock()),
        patch(
            "app.services.chat_service.RAGRetriever.retrieve_context",
            AsyncMock(return_value=RetrievedContext(chunks=[], query_scope=scope, reason="success")),
        ),
        patch(STREAM, AsyncMock(side_effect=RuntimeError(SECRET))),
        patch(ANSWER, AsyncMock(side_effect=RuntimeError(SECRET))),
    ):
        answer = client.post(f"{API}/chat/{path}/stream", json={"message": "What is adenocarcinoma?"})
    AppStatus.should_exit_event = None

    assert "server_error" in answer.text
    assert SECRET not in answer.text
    assert SECRET in caplog.text


@pytest.mark.parametrize(
    ("method", "path", "target"),
    [
        ("POST", "/chat/knowledge", "app.api.v1.chat.ChatService.knowledge_chat"),
        ("POST", f"/chat/prediction/{uuid.uuid4()}", "app.api.v1.chat.ChatService.prediction_chat"),
        ("POST", f"/predictions/{uuid.uuid4()}/summary", "app.api.v1.summary.LLMSummaryService.generate_summary"),
        ("GET", f"/predictions/{uuid.uuid4()}/summary", "app.api.v1.summary.LLMSummaryService.generate_summary"),
    ],
)
def test_an_unexpected_value_error_hides_its_text(sign_in, method, path, target):
    # Libraries raise ValueError too, for example when they cannot read data.
    body = {"message": "Hello"} if "/chat/" in path else None
    with patch(target, AsyncMock(side_effect=ValueError(SECRET))):
        answer = sign_in().request(method, f"{API}{path}", json=body)

    assert answer.status_code == 500
    assert SECRET not in answer.text


ENTRY = SimpleNamespace(id="m1", repository="owner/private-name", filename="m.tflite", format="tflite")


def test_a_failed_model_load_hides_the_cause():
    loader = ModelLoader(MagicMock())
    with patch.object(ModelLoader, "_load_model_sync", side_effect=RuntimeError(SECRET)):
        with pytest.raises(ModelLoadError) as error:
            asyncio.run(loader._load_into_memory(ENTRY, Path("m.tflite")))
    assert error.value.message == "Model 'm1' failed to load."


def test_a_failed_model_download_hides_the_cause():
    cache = MagicMock()
    cache.cache_path.return_value = Path("cache/m.tflite")
    with patch(
        "app.ml.downloader.huggingface_downloader.hf_hub_download", side_effect=RuntimeError(SECRET)
    ):
        with pytest.raises(ModelDownloadError) as error:
            asyncio.run(HuggingFaceDownloader(cache).download_model(ENTRY))
    assert error.value.message == "Failed to download model 'm1'."


def test_file_problems_hide_the_path(tmp_path):
    missing, broken, wrong = (tmp_path / name for name in ("missing", "broken", "wrong"))
    broken.write_text("{ private")
    wrong.write_text('{"private": 1}')

    with pytest.raises(ChecksumVerificationError) as no_file:
        HuggingFaceDownloader(MagicMock()).verify_checksum(missing, "0")
    with pytest.raises(ModelManifestError) as no_manifest:
        load_manifest_file(missing)
    with pytest.raises(ModelManifestError) as unreadable:
        load_manifest_file(broken)
    with pytest.raises(ModelManifestError) as invalid:
        load_manifest(wrong)

    for error in (no_file, no_manifest, unreadable, invalid):
        shown = f"{error.value.message} {error.value.errors}"
        assert str(tmp_path) not in shown
        assert "column" not in shown
        assert "private" not in shown
