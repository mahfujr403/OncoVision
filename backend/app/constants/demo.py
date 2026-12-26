"""Accounts whose sign-in is public, so any visitor can use them.

`tests/admin/test_demo_account_lists.py` compares these lists with the
login card, the seed script and migration 0005.
"""

from typing import Any, Final

# Shown on the website's login card (`DemoCredentials.tsx`).
LOGIN_CARD_EMAILS: Final[frozenset[str]] = frozenset({"recruiter@gmail.com", "user@gmail.com"})

# Created by `scripts/seed_demo_users.py`. Its first passwords stay readable in the public Git history.
SEED_SCRIPT_EMAILS: Final[frozenset[str]] = frozenset(
    {"admin@oncovision.ai", "user@oncovision.ai"}
)

DEMO_SIGN_IN_EMAILS: Final[frozenset[str]] = LOGIN_CARD_EMAILS | SEED_SCRIPT_EMAILS


def is_public_sign_in(email: str) -> bool:
    """Whether anyone can sign in with `email`."""
    return email.lower() in DEMO_SIGN_IN_EMAILS


def is_demo_account(user: Any) -> bool:
    """Whether `user` must be limited to demo data.

    A public sign-in stays limited even if its `is_demo` mark is missing,
    for example because the account was deleted and created again.
    """
    return bool(user.is_demo) or is_public_sign_in(user.email)
