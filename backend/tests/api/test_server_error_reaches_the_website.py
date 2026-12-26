"""The website can read an error only if the CORS headers are on it."""

from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi.testclient import TestClient

from app.database.session import get_db
from app.dependencies.auth import get_current_active_user
from app.main import create_application
from tests.api.test_summary_router import _make_user

SITE = "http://localhost:5173"


def test_an_unexpected_error_has_all_headers():
    app = create_application()

    @app.get("/broken")
    async def broken():
        raise RuntimeError("private detail")

    response = TestClient(app, raise_server_exceptions=False).get("/broken", headers={"Origin": SITE})

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == SITE
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.json()["request_id"] == response.headers["x-request-id"]
    assert response.json()["message"] == "An unexpected internal server error occurred."
    assert "private detail" not in response.text


def test_another_website_gets_no_permission():
    app = create_application()

    @app.get("/broken")
    async def broken():
        raise RuntimeError("private detail")

    response = TestClient(app, raise_server_exceptions=False).get("/broken", headers={"Origin": "https://other.invalid"})

    assert response.status_code == 500
    assert "access-control-allow-origin" not in response.headers


def test_an_unsaved_result_gets_a_helpful_message():
    app = create_application()
    app.dependency_overrides[get_current_active_user] = _make_user
    database = AsyncMock()
    database.execute.return_value.scalar_one_or_none = lambda: None
    app.dependency_overrides[get_db] = lambda: database

    response = TestClient(app).post(f"/api/v1/predictions/{uuid4()}/summary", json={"language": "en"})

    assert response.status_code == 404
    assert "saved" in response.json()["message"]
    assert "Save to history" in response.json()["message"]
