"""Demo workspace tests against a real, disposable PostgreSQL database with pgvector.

Skipped unless TEST_DATABASE_URL is set. OncoVision's tables are DROPPED before
each test, so `database_guard.py` first refuses anything that is not clearly a
test database. A remote one must also be named in TEST_DATABASE_HOST, and a
Neon one in TEST_NEON_PROJECT_ID.
"""

import asyncio
import os
import secrets
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.v1 import auth as auth_routes
from app.database.base import Base
from app.database.session import get_db
from app.llm.rate_limiter import RateLimiter
from app.main import app
from app.repositories.prediction_history_repository import SQLAlchemyPredictionHistoryRepository
from app.services.password_service import PasswordService
from tests.admin.demo_workspace import make_history
from tests.integration.database_guard import (
    MARKER_SCHEMA,
    UnsafeDatabaseError,
    check_address,
    check_contents,
    check_identity,
)

DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")
BACKEND = Path(__file__).resolve().parents[2]
PASSWORD = secrets.token_urlsafe(16)

ACCOUNTS = {
    "recruiter@gmail.com": "admin",
    "user@gmail.com": "user",
    "owner@example.org": "admin",
    "real.person@example.org": "user",
}

TABLES = sorted({*Base.metadata.tables, "alembic_version"})
ENUM_TYPES = ["prediction_history_status", "user_role"]

pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL is not set")


def _backend_command(*arguments: str) -> None:
    subprocess.run(
        [sys.executable, "-m", *arguments],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": DATABASE_URL},
        check=True,
        timeout=120,
    )


def _sql(statement: str, **values) -> list:
    async def run() -> list:
        engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
        try:
            async with engine.begin() as connection:
                result = await connection.execute(text(statement), values)
                return list(result.all()) if result.returns_rows else []
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _insert_account_like_the_previous_code(email: str, role: str) -> str:
    """Insert a user without naming `is_demo`, which the previous code does not know."""
    user_id = str(uuid.uuid4())
    _sql(
        "INSERT INTO users (id, full_name, email, password_hash, role, is_active, is_verified) "
        "VALUES (CAST(:id AS uuid), 'Test', :email, :hash, CAST(:role AS user_role), true, true)",
        id=user_id,
        email=email,
        hash=PasswordService().hash_password(PASSWORD),
        role=role,
    )
    return user_id


def _marked() -> set[str]:
    return {row[0] for row in _sql("SELECT email FROM users WHERE is_demo")}


def verify_test_database() -> None:
    """Stop unless this is the tests' own database. Marks it on first use, when it is empty."""
    check_address(os.environ)
    database, owner, role, neon_project = _sql(
        "SELECT datname, pg_get_userbyid(datdba), current_user, "
        "current_setting('neon.project_id', true) "
        "FROM pg_database WHERE datname = current_database()"
    )[0]
    check_identity(os.environ, database, owner, role, neon_project)

    visible = "nspname !~ '^pg_' AND nspname <> 'information_schema'"
    check_contents(
        schemas=[row[0] for row in _sql(f"SELECT nspname FROM pg_namespace WHERE {visible}")],
        owners={
            name: owner
            for name, owner in _sql(
                "SELECT relname, pg_get_userbyid(relowner) FROM pg_class "
                "JOIN pg_namespace n ON n.oid = relnamespace "
                f"WHERE relkind IN ('r', 'p', 'v', 'm', 'f', 'S', 'c') AND {visible} "
                "UNION ALL SELECT typname, pg_get_userbyid(typowner) FROM pg_type "
                f"JOIN pg_namespace n ON n.oid = typnamespace WHERE typtype IN ('e', 'd', 'r') AND {visible}"
            )
        },
        known=[*TABLES, *ENUM_TYPES],
        role=role,
    )
    _sql(f"CREATE SCHEMA IF NOT EXISTS {MARKER_SCHEMA}")


def _verify_or_stop() -> None:
    """End the whole test run, not only this test, when a safety check fails."""
    try:
        verify_test_database()
    except UnsafeDatabaseError as error:
        pytest.exit(f"Unsafe test database: {error}", returncode=3)


def _reset_test_database() -> None:
    """Drop only OncoVision's own tables and types. Anything depending on them stops the drop."""
    _verify_or_stop()
    _sql(f"DROP TABLE IF EXISTS {', '.join(TABLES)}")
    _sql(f"DROP TYPE IF EXISTS {', '.join(ENUM_TYPES)}")


@pytest.fixture
def user_ids() -> dict[str, str]:
    """A reset database at revision 0004 with two public and two private accounts."""
    _reset_test_database()
    _backend_command("alembic", "upgrade", "0004")
    return {
        email: _insert_account_like_the_previous_code(email, role)
        for email, role in ACCOUNTS.items()
    }


@pytest.fixture
def client(user_ids, monkeypatch):
    """The real application on the migrated database, with one prediction per normal user."""
    _backend_command("alembic", "upgrade", "head")
    engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

    async def save_predictions() -> None:
        for email in ("user@gmail.com", "real.person@example.org"):
            async with sessions() as session:
                await SQLAlchemyPredictionHistoryRepository(session).save(
                    make_history(user_id=user_ids[email], history_id=str(uuid.uuid4()))
                )

    async def test_db():
        async with sessions() as session:
            yield session

    asyncio.run(save_predictions())
    monkeypatch.setattr(auth_routes, "_login_rate_limiter", RateLimiter())
    app.dependency_overrides[get_db] = test_db
    yield TestClient(app)
    app.dependency_overrides.clear()
    asyncio.run(engine.dispose())


def _sign_in(client: TestClient, email: str) -> dict:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _headers(session: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}


class TestMigration:
    def test_upgrade_marks_public_accounts_only(self, user_ids) -> None:
        _backend_command("alembic", "upgrade", "head")

        assert _marked() == {"recruiter@gmail.com", "user@gmail.com"}

    def test_previous_code_can_still_add_users_after_the_upgrade(self, user_ids) -> None:
        _backend_command("alembic", "upgrade", "head")
        _insert_account_like_the_previous_code("late@example.org", "user")

        assert "late@example.org" not in _marked()

    def test_downgrade_keeps_accounts_and_upgrade_marks_them_again(self, user_ids) -> None:
        _backend_command("alembic", "upgrade", "head")
        _backend_command("alembic", "downgrade", "0004")

        assert {row[0] for row in _sql("SELECT email FROM users")} == set(ACCOUNTS)
        assert not _sql(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'users' AND column_name = 'is_demo'"
        )

        _backend_command("alembic", "upgrade", "head")
        assert _marked() == {"recruiter@gmail.com", "user@gmail.com"}

    def test_sample_script_can_run_twice_and_changes_no_other_account(self, user_ids) -> None:
        _backend_command("alembic", "upgrade", "head")
        others = "SELECT * FROM users WHERE email NOT LIKE 'sample.user%' ORDER BY email"
        before = _sql(others)

        _backend_command("scripts.seed_sample_accounts")
        _backend_command("scripts.seed_sample_accounts")

        assert _sql("SELECT count(*) FROM users WHERE email LIKE 'sample.user%' AND is_demo")[0][0] == 8
        assert _sql(others) == before


class TestRecruiter:
    def test_sees_demo_data_only(self, client, user_ids) -> None:
        headers = _headers(_sign_in(client, "recruiter@gmail.com"))
        real_id = user_ids["real.person@example.org"]
        real_record = _sql(
            "SELECT id FROM prediction_history WHERE user_id = CAST(:id AS uuid)", id=real_id
        )[0][0]

        def get(path: str):
            return client.get(f"/api/v1/admin/{path}", headers=headers)

        assert get("users").json()["data"]["pagination"]["total_records"] == 2
        assert get("history").json()["data"]["pagination"]["total_records"] == 1
        assert get("analytics").json()["data"]["total_predictions"] == 1
        for path in ("users", "history", "analytics"):
            assert "example.org" not in get(path).text
        assert get(f"users/{real_id}").status_code == 404
        assert get(f"history/{real_record}").status_code == 404

    def test_cannot_change_a_real_or_shared_account(self, client, user_ids) -> None:
        headers = _headers(_sign_in(client, "recruiter@gmail.com"))

        for email, expected in (("real.person@example.org", 404), ("user@gmail.com", 403)):
            path = f"/api/v1/admin/users/{user_ids[email]}/deactivate"
            assert client.post(path, headers=headers).status_code == expected

        assert not _sql("SELECT 1 FROM users WHERE NOT is_active")

    def test_can_switch_a_sample_account_off_and_on(self, client) -> None:
        _backend_command("scripts.seed_sample_accounts")
        headers = _headers(_sign_in(client, "recruiter@gmail.com"))
        query = "SELECT id, is_active FROM users WHERE email = 'sample.user1@example.com'"
        sample_id = _sql(query)[0][0]

        for action, expected in (("deactivate", False), ("activate", True)):
            path = f"/api/v1/admin/users/{sample_id}/{action}"
            assert client.post(path, headers=headers).status_code == 200
            assert _sql(query)[0][1] is expected

    def test_one_visitor_cannot_end_another_visitors_session(self, client) -> None:
        first = _sign_in(client, "recruiter@gmail.com")
        second = _sign_in(client, "recruiter@gmail.com")

        refused = client.post("/api/v1/auth/logout-all", headers=_headers(first))
        client.post("/api/v1/auth/logout", json={"refresh_token": first["refresh_token"]})

        def refresh(session: dict) -> int:
            body = {"refresh_token": session["refresh_token"]}
            return client.post("/api/v1/auth/refresh", json=body).status_code

        assert refused.status_code == 403
        assert refresh(first) == 401
        assert refresh(second) == 200


class TestOthers:
    def test_private_admin_still_sees_everything(self, client) -> None:
        headers = _headers(_sign_in(client, "owner@example.org"))

        users = client.get("/api/v1/admin/users", headers=headers).json()["data"]
        history = client.get("/api/v1/admin/history", headers=headers).json()["data"]

        assert users["pagination"]["total_records"] == len(ACCOUNTS)
        assert history["pagination"]["total_records"] == 2

    def test_normal_and_signed_out_visitors_are_refused(self, client) -> None:
        headers = _headers(_sign_in(client, "user@gmail.com"))

        assert client.get("/api/v1/admin/users", headers=headers).status_code == 403
        assert client.get("/api/v1/admin/users").status_code == 401
