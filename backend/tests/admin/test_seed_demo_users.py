"""The demo seed script takes its passwords from the environment and keeps them secret."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.models.enums import UserRole
from app.services.password_service import PasswordService
from scripts import seed_demo_users as script
from tests.admin.doubles import make_user

BACKEND = Path(__file__).resolve().parents[2]
ADMIN_PASSWORD = "Only-for-tests-1a"
USER_PASSWORD = "Only-for-tests-2b"
SETTINGS = {"DEMO_ADMIN_PASSWORD": ADMIN_PASSWORD, "DEMO_USER_PASSWORD": USER_PASSWORD}


class FakeDatabase:
    """Stands in for the session and the user repository."""

    def __init__(self) -> None:
        self.users: dict = {}
        self.opened = False
        self.committed = False

    async def __aenter__(self) -> "FakeDatabase":
        self.opened = True
        return self

    async def __aexit__(self, *_error: object) -> None:
        return None

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self.committed = True

    async def get_by_email(self, email: str):
        return self.users.get(email)

    async def create(self, user):
        self.users[user.email] = user
        return user


@pytest.fixture
def database(monkeypatch, tmp_path) -> FakeDatabase:
    fake = FakeDatabase()
    monkeypatch.setattr(script, "AsyncSessionLocal", lambda: fake)
    monkeypatch.setattr(script, "UserRepository", lambda _session: fake)
    monkeypatch.chdir(tmp_path)  # A developer's own .env must not matter.
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)
    return fake


@pytest.fixture
def passwords(monkeypatch) -> None:
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)


def test_accounts_get_the_passwords_from_the_settings(database, passwords) -> None:
    asyncio.run(script.seed_demo_users())

    check = PasswordService().verify_password
    admin = database.users["admin@oncovision.ai"]
    user = database.users["user@oncovision.ai"]
    assert check(ADMIN_PASSWORD, admin.password_hash)
    assert check(USER_PASSWORD, user.password_hash)
    assert (admin.role, user.role) == (UserRole.ADMIN, UserRole.USER)
    assert admin.is_demo and user.is_demo
    assert database.committed


def test_existing_account_gets_the_new_password(database, passwords) -> None:
    old = make_user(email="admin@oncovision.ai")
    database.users[old.email] = old

    asyncio.run(script.seed_demo_users())

    assert database.users[old.email] is old
    assert PasswordService().verify_password(ADMIN_PASSWORD, old.password_hash)
    assert old.is_demo


def test_output_holds_no_password(database, passwords, capsys) -> None:
    asyncio.run(script.seed_demo_users())

    output = "".join(capsys.readouterr())
    assert "admin@oncovision.ai" in output
    assert ADMIN_PASSWORD not in output
    assert USER_PASSWORD not in output


@pytest.mark.parametrize("missing", list(SETTINGS))
@pytest.mark.parametrize("value", [None, "", "tooweakpassword"])
def test_stops_before_the_database_without_a_good_password(
    database, passwords, monkeypatch, missing, value
) -> None:
    if value is None:
        monkeypatch.delenv(missing)
    else:
        monkeypatch.setenv(missing, value)

    with pytest.raises(SystemExit) as stop:
        asyncio.run(script.seed_demo_users())

    message = str(stop.value)
    assert missing in message
    assert "tooweakpassword" not in message
    assert ADMIN_PASSWORD not in message and USER_PASSWORD not in message
    assert not database.opened


def test_passwords_can_come_from_the_env_file(database, tmp_path) -> None:
    lines = [f"{name}={value}" for name, value in SETTINGS.items()]
    (tmp_path / ".env").write_text("\n".join(lines), encoding="utf-8")

    asyncio.run(script.seed_demo_users())

    admin = database.users["admin@oncovision.ai"]
    assert PasswordService().verify_password(ADMIN_PASSWORD, admin.password_hash)


def test_script_loads_on_its_own(tmp_path) -> None:
    """As a command, nothing else has loaded the models that `User` refers to."""
    code = (
        "import scripts.seed_demo_users\n"
        "from sqlalchemy.orm import configure_mappers\n"
        "configure_mappers()"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(BACKEND)}, timeout=60,
    )
    assert result.returncode == 0, result.stderr[-500:]
