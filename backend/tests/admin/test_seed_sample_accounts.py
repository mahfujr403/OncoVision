"""Checks the fixed accounts created by `scripts.seed_sample_accounts`."""

from app.constants.demo import DEMO_SIGN_IN_EMAILS
from app.models.enums import UserRole
from scripts.seed_sample_accounts import SAMPLE_ACCOUNTS


def test_sample_accounts_are_clearly_not_real_people() -> None:
    assert len(SAMPLE_ACCOUNTS) == 8
    for account in SAMPLE_ACCOUNTS:
        assert account["full_name"].startswith("Sample User ")
        assert account["email"].endswith("@example.com")
        assert account["email"] not in DEMO_SIGN_IN_EMAILS
        assert account["role"] is UserRole.USER
        # Nobody can sign in: no password is written anywhere.
        assert "password" not in account
