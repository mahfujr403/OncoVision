"""The demo limits only work if every published sign-in is on one list.

A sign-in counts as published when its password can be read by anyone: on
the website's login card, or in the public Git history of the seed script.
"""

import re
from pathlib import Path
from types import SimpleNamespace

from app.constants.demo import (
    DEMO_SIGN_IN_EMAILS,
    LOGIN_CARD_EMAILS,
    SEED_SCRIPT_EMAILS,
    is_demo_account,
)

BACKEND = Path(__file__).resolve().parents[2]
LOGIN_CARD = BACKEND.parent / "Frontend/src/features/auth/components/DemoCredentials.tsx"
MIGRATION = BACKEND / "alembic/versions/0005_demo_accounts.py"
SEED_SCRIPT = BACKEND / "scripts/seed_demo_users.py"

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _emails_in(path: Path) -> set[str]:
    return set(EMAIL.findall(path.read_text(encoding="utf-8")))


def test_login_card_accounts_are_limited() -> None:
    assert _emails_in(LOGIN_CARD) == LOGIN_CARD_EMAILS


def test_seed_script_accounts_are_limited() -> None:
    assert _emails_in(SEED_SCRIPT) == SEED_SCRIPT_EMAILS


def test_migration_marks_every_published_account() -> None:
    assert _emails_in(MIGRATION) == DEMO_SIGN_IN_EMAILS


def test_list_is_lower_case() -> None:
    assert all(email == email.lower() for email in DEMO_SIGN_IN_EMAILS)


def test_public_sign_in_stays_limited_without_its_mark() -> None:
    for email in ("recruiter@gmail.com", "Recruiter@Gmail.com", "admin@oncovision.ai"):
        assert is_demo_account(SimpleNamespace(email=email, is_demo=False)) is True


def test_only_marked_or_public_accounts_are_limited() -> None:
    assert is_demo_account(SimpleNamespace(email="sample.user1@example.com", is_demo=True)) is True
    assert is_demo_account(SimpleNamespace(email="owner@example.org", is_demo=False)) is False
    # An unsaved model has no mark yet.
    assert is_demo_account(SimpleNamespace(email="owner@example.org", is_demo=None)) is False
