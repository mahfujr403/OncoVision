"""An access token must stop working when its session ends.

These tests send real requests through the real sign-in code. Only the
database differs: a temporary SQLite database replaces PostgreSQL.
"""

import uuid
from datetime import timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1 import auth as auth_routes
from app.database.database import get_db
from app.llm.rate_limiter import RateLimiter
from app.main import app
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.services.jwt_service import JWTService, TokenType
from app.services.password_service import PasswordService
from tests.admin.doubles import make_user

AUTH = "/api/v1/auth"
EMAIL = "owner@example.org"
PASSWORD = "A-test-password-1"


class AsyncSessionView:
    """Offers a normal session through the `await` calls the code expects."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self.add = session.add

    def __getattr__(self, name):
        async def call(*args, **kwargs):
            return getattr(self._session, name)(*args, **kwargs)

        return call


def _add_time_zone(token: RefreshToken, *_) -> None:
    """SQLite forgets the time zone that PostgreSQL keeps."""
    if token.expires_at.tzinfo is None:
        token.__dict__["expires_at"] = token.expires_at.replace(tzinfo=timezone.utc)


@pytest.fixture
def database(monkeypatch):
    for name in ("_login_rate_limiter", "_account_rate_limiter"):
        monkeypatch.setattr(auth_routes, name, RateLimiter())
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    User.__table__.create(engine)
    RefreshToken.__table__.create(engine)
    for moment in ("load", "refresh"):
        event.listen(RefreshToken, moment, _add_time_zone)
    with Session(engine, expire_on_commit=False, autoflush=False) as session:
        user = make_user(email=EMAIL)
        user.password_hash = PasswordService().hash_password(PASSWORD)
        session.add(user)
        session.commit()
        app.dependency_overrides[get_db] = lambda: AsyncSessionView(session)
        yield session
        app.dependency_overrides.clear()
    for moment in ("load", "refresh"):
        event.remove(RefreshToken, moment, _add_time_zone)


@pytest.fixture
def client(database) -> TestClient:
    return TestClient(app)


def sign_in(client: TestClient) -> dict:
    answer = client.post(f"{AUTH}/login", json={"email": EMAIL, "password": PASSWORD})
    assert answer.status_code == 200, answer.text
    return answer.json()["data"]


def who_am_i(client: TestClient, session: dict) -> int:
    return client.get(f"{AUTH}/me", headers=_header(session)).status_code


def _header(session: dict) -> dict:
    return {"Authorization": f"Bearer {session['access_token']}"}


def test_access_ends_at_sign_out(client):
    session = sign_in(client)
    assert who_am_i(client, session) == 200

    client.post(f"{AUTH}/logout", json={"refresh_token": session["refresh_token"]})

    assert who_am_i(client, session) == 401


def test_sign_out_leaves_the_other_sessions_of_the_account_open(client):
    # Everyone who tries the demo shares one account.
    leaving, staying = sign_in(client), sign_in(client)

    client.post(f"{AUTH}/logout", json={"refresh_token": leaving["refresh_token"]})

    assert who_am_i(client, leaving) == 401
    assert who_am_i(client, staying) == 200


def test_sign_out_everywhere_ends_every_session(client):
    first, second = sign_in(client), sign_in(client)

    assert client.post(f"{AUTH}/logout-all", headers=_header(first)).status_code == 200

    assert who_am_i(client, first) == 401
    assert who_am_i(client, second) == 401


def test_sign_out_after_a_renewal_ends_the_newest_access(client):
    old = sign_in(client)
    answer = client.post(f"{AUTH}/refresh", json={"refresh_token": old["refresh_token"]})
    new = answer.json()["data"]
    assert who_am_i(client, new) == 200
    assert who_am_i(client, old) == 401

    client.post(f"{AUTH}/logout", json={"refresh_token": new["refresh_token"]})

    assert who_am_i(client, new) == 401


def test_a_session_from_before_the_release_continues_after_a_renewal(client, database):
    session = sign_in(client)
    user_id = database.query(User).one().id
    # Tokens used to say nothing about their session.
    old_token = JWTService()._create_token(
        user_id, TokenType.ACCESS, timedelta(hours=2), {"role": "user"}
    )
    assert who_am_i(client, {"access_token": old_token}) == 401

    answer = client.post(f"{AUTH}/refresh", json={"refresh_token": session["refresh_token"]})

    assert who_am_i(client, answer.json()["data"]) == 200


@pytest.mark.parametrize("session_id", [str(uuid.uuid4()), "not an id", 7, None])
def test_an_unknown_session_is_refused(client, database, session_id):
    user_id = database.query(User).one().id
    token = JWTService()._create_token(
        user_id, TokenType.ACCESS, timedelta(hours=2), {"role": "user", "sid": session_id}
    )
    assert who_am_i(client, {"access_token": token}) == 401


def test_the_session_of_another_account_is_refused(client, database):
    sign_in(client)
    other = make_user(email="other@example.org")
    database.add(other)
    database.commit()
    session_id = str(database.query(RefreshToken).one().id)
    token = JWTService()._create_token(
        other.id, TokenType.ACCESS, timedelta(hours=2), {"role": "user", "sid": session_id}
    )
    assert who_am_i(client, {"access_token": token}) == 401


def test_a_switched_off_account_still_gets_its_own_message(client, database):
    session = sign_in(client)
    database.query(User).one().is_active = False
    database.commit()
    assert who_am_i(client, session) == 403
