"""The sign-in limit must hold when the caller writes the address headers."""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.v1 import auth as auth_routes
from app.constants.demo import LOGIN_CARD_EMAILS
from app.core.config import settings
from app.core.exceptions import InvalidCredentialsError
from app.dependencies.services import get_auth_service
from app.llm.rate_limiter import RateLimiter
from app.main import app
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.refresh_token_repository import RefreshTokenRepository
from tests.admin.doubles import make_user

LOGIN_URL = "/api/v1/auth/login"
REGISTER_URL = "/api/v1/auth/register"
OWNER = "owner@example.org"


@pytest.fixture
def service(monkeypatch) -> MagicMock:
    """Refuses every password. No account has signed in from anywhere yet."""
    for name in ("_login_rate_limiter", "_account_rate_limiter", "_register_rate_limiter"):
        monkeypatch.setattr(auth_routes, name, RateLimiter(), raising=False)
    monkeypatch.setattr(settings, "RENDER", False)
    fake = MagicMock()
    fake.login = AsyncMock(side_effect=InvalidCredentialsError("Invalid email or password."))
    fake.has_signed_in_from = AsyncMock(return_value=False)
    app.dependency_overrides[get_auth_service] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_auth_service, None)


@pytest.fixture
def on_render(service, monkeypatch) -> MagicMock:
    monkeypatch.setattr(settings, "RENDER", True)
    return service


def connected_from(address: str) -> TestClient:
    async def app_seen_from(scope, receive, send) -> None:
        await app({**scope, "client": (address, 50000)}, receive, send)

    return TestClient(app_seen_from)


def sign_in(email: str = OWNER, connection: str = "192.0.2.1", **headers: str):
    client = connected_from(connection)
    sent = {name.replace("_", "-"): value for name, value in headers.items()}
    return client.post(LOGIN_URL, json={"email": email, "password": "wrong"}, headers=sent)


def statuses(number: int, **changing) -> list[int]:
    """Sign in `number` times. Each value in `changing` is a function of the turn."""
    return [
        sign_in(**{name: value(turn) for name, value in changing.items()}).status_code
        for turn in range(number)
    ]


# --- Which address counts ---


def test_made_up_forwarded_address_does_not_reset_the_limit(service) -> None:
    results = statuses(6, X_Forwarded_For=lambda turn: f"198.51.100.{turn}")
    assert results == [401] * 5 + [429]


def test_made_up_forwarded_address_does_not_reset_the_limit_on_render(on_render) -> None:
    results = statuses(
        6,
        X_Forwarded_For=lambda turn: f"198.51.100.{turn}, 203.0.113.5",
        CF_Connecting_IP=lambda _turn: "203.0.113.5",
    )
    assert results == [401] * 5 + [429]


def test_made_up_cloudflare_address_is_ignored_outside_render(service) -> None:
    results = statuses(6, CF_Connecting_IP=lambda turn: f"198.51.100.{turn}")
    assert results == [401] * 5 + [429]


def test_visitors_behind_the_same_render_proxy_are_counted_apart(on_render) -> None:
    assert statuses(6, CF_Connecting_IP=lambda _turn: "203.0.113.5")[-1] == 429
    assert sign_in(email="other@example.org", CF_Connecting_IP="203.0.113.6").status_code == 401


@pytest.mark.parametrize("value", ["", "not-an-address", "x" * 5000])
def test_unusable_cloudflare_address_falls_back_to_the_connection(on_render, value) -> None:
    assert statuses(6, CF_Connecting_IP=lambda _turn: value) == [401] * 5 + [429]
    assert on_render.login.await_args.kwargs["ip_address"] == "192.0.2.1"


def test_one_ipv6_network_counts_as_one_caller(on_render) -> None:
    """One home connection owns billions of addresses that start the same."""
    results = statuses(6, CF_Connecting_IP=lambda turn: f"2001:db8:1:2::{turn + 1:x}")
    assert results == [401] * 5 + [429]
    assert sign_in(CF_Connecting_IP="2001:db8:1:3::1").status_code == 401


def test_saved_address_is_the_real_one(on_render) -> None:
    sign_in(CF_Connecting_IP="2001:db8::7", X_Forwarded_For="198.51.100.1")
    assert on_render.login.await_args.kwargs["ip_address"] == "2001:db8::7"


def test_made_up_address_does_not_reset_the_registration_limit(service) -> None:
    service.register = AsyncMock(return_value=make_user())
    client = TestClient(app)
    results = []
    for turn in range(4):
        body = {
            "email": f"new{turn}@example.org",
            "full_name": "New User",
            "password": "Only-for-tests-1a",
            "confirm_password": "Only-for-tests-1a",
        }
        headers = {"X-Forwarded-For": f"198.51.100.{turn}"}
        results.append(client.post(REGISTER_URL, json=body, headers=headers).status_code)
    assert results == [201] * 3 + [429]


# --- The limit per account ---


def from_many_addresses(number: int, email: str = OWNER) -> list[int]:
    return [
        sign_in(email=email, connection=f"198.51.100.{turn}").status_code for turn in range(number)
    ]


def test_many_real_addresses_together_are_slowed_for_one_account(service) -> None:
    assert from_many_addresses(22) == [401] * 20 + [429] * 2
    assert service.login.await_count == 20

    refused = sign_in(connection="203.0.113.1")
    assert 1 <= int(refused.headers["Retry-After"]) <= 900
    assert sign_in(email="other@example.org", connection="203.0.113.1").status_code == 401


def test_email_spelling_does_not_reset_the_account_limit(service) -> None:
    from_many_addresses(20)
    assert sign_in(email="OWNER@Example.org", connection="203.0.113.1").status_code == 429


def test_account_limit_ends_after_its_window(service) -> None:
    from_many_addresses(20)
    counted = auth_routes._account_rate_limiter.requests
    for key in counted:
        counted[key] = [moment - 901 for moment in counted[key]]
    assert sign_in(connection="203.0.113.1").status_code == 401


def test_owner_can_sign_in_from_a_known_address_during_an_attack(service) -> None:
    from_many_addresses(20)
    service.login = AsyncMock(return_value=(make_user(email=OWNER), "access", "refresh"))
    service.has_signed_in_from = AsyncMock(side_effect=lambda _email, ip: ip == "203.0.113.9")

    assert sign_in(connection="203.0.113.9").status_code == 200
    service.has_signed_in_from.assert_awaited_with(OWNER, "203.0.113.9")


def test_known_address_still_has_the_address_limit(service) -> None:
    from_many_addresses(20)
    service.has_signed_in_from = AsyncMock(return_value=True)
    assert statuses(6, connection=lambda _turn: "203.0.113.9") == [401] * 5 + [429]


def test_successful_sign_in_clears_the_account_count(service) -> None:
    from_many_addresses(19)
    refuse = service.login
    service.login = AsyncMock(return_value=(make_user(email=OWNER), "access", "refresh"))
    assert sign_in(connection="203.0.113.9").status_code == 200
    service.login = refuse
    assert from_many_addresses(20) == [401] * 20


@pytest.mark.parametrize("email", sorted(LOGIN_CARD_EMAILS))
def test_nobody_can_block_the_public_demo_sign_in(service, email) -> None:
    """Its password is public, so a limit per account would only shut out recruiters."""
    assert from_many_addresses(25, email=email) == [401] * 25


def test_the_two_limits_do_not_share_a_counter() -> None:
    """The one-minute address limit would drop the 15-minute account counts."""
    assert auth_routes._account_rate_limiter is not auth_routes._login_rate_limiter


# --- Which addresses an account has used ---


class AsyncView:
    """Runs the repository's real query on an ordinary SQLite session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    async def execute(self, statement):
        return self._session.execute(statement)


@pytest.mark.parametrize(
    ("email", "address", "known"),
    [
        (OWNER, "203.0.113.9", True),
        (OWNER, "203.0.113.10", False),
        (OWNER, "2001:db8:1:2::ffff", True),
        (OWNER, "2001:db8:1:3::1", False),
        (OWNER, "unknown", False),
        ("other@example.org", "203.0.113.9", False),
        ("nobody@example.org", "203.0.113.9", False),
    ],
)
def test_only_addresses_of_that_account_are_known(email, address, known) -> None:
    from app.services.auth_service import AuthService

    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    RefreshToken.__table__.create(engine)
    with Session(engine) as session:
        for owner, used in (
            (OWNER, ["203.0.113.9", "2001:db8:1:2::1", None, "made up, by a caller", "unknown"]),
            ("other@example.org", ["198.51.100.77"]),
        ):
            user = make_user(email=owner)
            session.add(user)
            session.flush()
            for ip in used:
                session.add(
                    RefreshToken(
                        user_id=user.id,
                        token_hash=uuid.uuid4().hex,
                        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
                        ip_address=ip,
                    )
                )
        session.flush()
        tokens = RefreshTokenRepository(AsyncView(session))
        service = AuthService(None, None, tokens, None, None, settings)
        assert asyncio.run(service.has_signed_in_from(email, address)) is known
