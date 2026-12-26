"""Router-level tests for the shared demo administrator.

Checks what a visitor who uses the published demo admin sign-in receives
from every administrative endpoint, through the full FastAPI stack.
"""

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core.settings import get_settings
from app.database.session import get_db
from app.dependencies.auth import get_current_active_user, require_admin
from app.dependencies.services import (
    get_admin_analytics_service,
    get_admin_history_service,
    get_admin_user_service,
    get_auth_service,
)
from app.main import app
from app.services.admin_analytics_service import AdminAnalyticsService
from app.services.admin_history_service import AdminHistoryService
from app.services.admin_user_service import AdminUserService
from app.services.prediction_analytics_service import PredictionAnalyticsService
from app.services.prediction_history_service import PredictionHistoryService
from tests.admin.demo_workspace import make_accounts, make_history
from tests.admin.doubles import (
    AdminAwarePredictionHistoryRepository,
    FakeSession,
    FakeUserRepository,
)

ADMIN = "/api/v1/admin"

# Every endpoint an administrator can call, and why it is safe for a visitor
# who signed in with the published demo admin account. A new admin endpoint
# makes `test_every_admin_endpoint_was_reviewed` fail until it is added here,
# so nobody can forget to decide what the demo admin may see.
REVIEWED_ADMIN_ENDPOINTS = {
    ("GET", f"{ADMIN}/users"): "demo accounts only",
    ("GET", f"{ADMIN}/users/{{user_id}}"): "demo accounts only",
    ("POST", f"{ADMIN}/users/{{user_id}}/activate"): "sample accounts only",
    ("POST", f"{ADMIN}/users/{{user_id}}/deactivate"): "sample accounts only",
    ("GET", f"{ADMIN}/history"): "demo accounts' records only",
    ("GET", f"{ADMIN}/history/{{history_id}}"): "demo accounts' records only",
    ("GET", f"{ADMIN}/analytics"): "demo accounts' records only",
    ("GET", f"{ADMIN}/system"): "no personal data",
    ("GET", "/api/v1/monitoring"): "no personal data",
    ("POST", f"{ADMIN}/knowledge/ingest"): "dry run only",
    ("GET", "/api/v1/system"): "refused",
    ("GET", "/api/v1/system/runtime"): "no personal data",
    ("GET", "/api/v1/system/models/status"): "no personal data",
    ("GET", "/api/v1/system/test-llm"): "refused",
}


@pytest.fixture
def accounts():
    return make_accounts()


@pytest.fixture
def sign_in(accounts):
    """Return a function giving a client signed in as one of `accounts`."""
    users = FakeUserRepository(list(accounts.values()))
    demo_owner_id = str(accounts["demo_user"].id)
    records = AdminAwarePredictionHistoryRepository(
        [
            make_history(user_id=demo_owner_id, history_id="demo-record"),
            make_history(user_id=str(accounts["real_user"].id), history_id="real-record"),
        ],
        demo_owner_ids={demo_owner_id},
    )
    history = AdminHistoryService(PredictionHistoryService(records), user_repository=users)
    analytics = AdminAnalyticsService(PredictionAnalyticsService(records))

    app.dependency_overrides[get_admin_user_service] = lambda: AdminUserService(
        session=FakeSession(), user_repository=users
    )
    app.dependency_overrides[get_admin_history_service] = lambda: history
    app.dependency_overrides[get_admin_analytics_service] = lambda: analytics
    app.dependency_overrides[get_db] = lambda: None

    def _sign_in(name: str) -> TestClient:
        app.dependency_overrides[get_current_active_user] = lambda: accounts[name]
        return TestClient(app)

    yield _sign_in
    app.dependency_overrides.clear()


def _requires_admin(dependant) -> bool:
    return any(
        dependency.call is require_admin or _requires_admin(dependency)
        for dependency in dependant.dependencies
    )


def test_every_admin_endpoint_was_reviewed() -> None:
    admin_endpoints = {
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute) and _requires_admin(route.dependant)
        for method in route.methods
    }

    assert admin_endpoints == set(REVIEWED_ADMIN_ENDPOINTS)


class TestDemoAdmin:
    def test_no_response_contains_a_real_address(self, sign_in) -> None:
        client = sign_in("demo_admin")

        for path in ("users", "history", "analytics"):
            response = client.get(f"{ADMIN}/{path}")
            assert response.status_code == 200
            assert "example.org" not in response.text

    def test_totals_count_demo_data_only(self, sign_in) -> None:
        client = sign_in("demo_admin")

        users = client.get(f"{ADMIN}/users").json()["data"]
        history = client.get(f"{ADMIN}/history").json()["data"]
        analytics = client.get(f"{ADMIN}/analytics").json()["data"]

        assert users["pagination"]["total_records"] == 3
        assert history["pagination"]["total_records"] == 1
        assert analytics["total_predictions"] == 1

    def test_real_data_is_not_found(self, sign_in, accounts) -> None:
        client = sign_in("demo_admin")
        real_id = accounts["real_user"].id

        assert client.get(f"{ADMIN}/users/{real_id}").status_code == 404
        assert client.post(f"{ADMIN}/users/{real_id}/deactivate").status_code == 404
        assert client.get(f"{ADMIN}/history/real-record").status_code == 404
        assert accounts["real_user"].is_active is True

    def test_filtering_by_a_real_owner_returns_nothing(self, sign_in, accounts) -> None:
        client = sign_in("demo_admin")
        real_owner = {"user_id": str(accounts["real_user"].id)}

        history = client.get(f"{ADMIN}/history", params=real_owner).json()["data"]
        analytics = client.get(f"{ADMIN}/analytics", params=real_owner).json()["data"]

        assert history["items"] == []
        assert analytics["total_predictions"] == 0

    def test_can_switch_a_sample_account_off_and_on(self, sign_in, accounts) -> None:
        client = sign_in("demo_admin")
        sample = f"{ADMIN}/users/{accounts['sample'].id}"

        off = client.post(f"{sample}/deactivate")
        on = client.post(f"{sample}/activate")

        assert off.json()["data"]["user"]["is_active"] is False
        assert on.json()["data"]["user"]["is_active"] is True

    def test_cannot_lock_out_the_next_visitor(self, sign_in, accounts) -> None:
        client = sign_in("demo_admin")

        response = client.post(f"{ADMIN}/users/{accounts['demo_user'].id}/deactivate")

        assert response.status_code == 403
        assert accounts["demo_user"].is_active is True

    def test_knowledge_ingestion_cannot_be_saved(self, sign_in, monkeypatch) -> None:
        monkeypatch.setattr(get_settings(), "ADMIN_INGESTION_ENDPOINT_ENABLED", True)
        client = sign_in("demo_admin")

        response = client.post(
            f"{ADMIN}/knowledge/ingest",
            json={"dry_run": False, "confirm_live_ingestion": True},
        )

        assert response.status_code == 403

    def test_folders_on_the_server_are_refused(self, sign_in) -> None:
        assert sign_in("demo_admin").get("/api/v1/system").status_code == 403

    def test_live_gemini_test_is_refused(self, sign_in) -> None:
        assert sign_in("demo_admin").get("/api/v1/system/test-llm").status_code == 403

    def test_sign_out_everywhere_is_refused(self, sign_in) -> None:
        class NoSignOut:
            async def logout_all_devices(self, user_id) -> None:
                raise AssertionError("Other visitors' sessions must not be revoked.")

        client = sign_in("demo_user")
        app.dependency_overrides[get_auth_service] = NoSignOut

        assert client.post("/api/v1/auth/logout-all").status_code == 403

    def test_profile_says_that_the_account_is_shared(self, sign_in) -> None:
        demo = sign_in("demo_admin").get("/api/v1/auth/me").json()["data"]["user"]
        private = sign_in("private_admin").get("/api/v1/auth/me").json()["data"]["user"]

        assert demo["is_demo"] is True
        assert private["is_demo"] is False


class TestPrivateAdmin:
    def test_still_sees_everything(self, sign_in, accounts) -> None:
        client = sign_in("private_admin")

        users = client.get(f"{ADMIN}/users").json()["data"]
        history = client.get(f"{ADMIN}/history").json()["data"]
        analytics = client.get(f"{ADMIN}/analytics").json()["data"]

        assert users["pagination"]["total_records"] == 5
        assert history["pagination"]["total_records"] == 2
        assert analytics["total_predictions"] == 2
        assert client.get(f"{ADMIN}/history/real-record").status_code == 200
