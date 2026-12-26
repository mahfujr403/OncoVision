"""Seed fixed demo credentials for recruiter/reviewer sign-in.

Creates (or resets) exactly two accounts:

    admin@oncovision.ai  (role: admin, password from DEMO_ADMIN_PASSWORD)
    user@oncovision.ai   (role: user, password from DEMO_USER_PASSWORD)

Set both passwords as environment variables or in `backend/.env`. They
follow the same rules as a registration. The script stops before it touches
the database if one is missing or weak, and it never prints them.

Safe to run multiple times: if an account already exists it is updated
in place (password reset, activated, verified) rather than duplicated.

Usage (from the `backend/` directory, with the venv/deps installed and
DATABASE_URL pointing at the target database):

    python -m scripts.seed_demo_users

Earlier versions of this file held two fixed passwords, which stay readable
in the Git history. Do not use them again. Both accounts are marked
`is_demo`, which limits the demo admin to demo accounts.

Do NOT run this against the live database: it adds a second demo admin
sign-in. To give the demo admin accounts to manage, run
`scripts/seed_sample_accounts.py` instead.
"""

import asyncio

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.database.session import AsyncSessionLocal
from app.models.enums import UserRole
from app.models.refresh_token import RefreshToken  # noqa: F401 -- `User` refers to it by name
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import PASSWORD_MIN_LENGTH, RegisterRequest
from app.services.password_service import PasswordService

DEMO_ACCOUNTS = [
    {
        "full_name": "Demo Admin",
        "email": "admin@oncovision.ai",
        "password_setting": "DEMO_ADMIN_PASSWORD",
        "role": UserRole.ADMIN,
    },
    {
        "full_name": "Demo User",
        "email": "user@oncovision.ai",
        "password_setting": "DEMO_USER_PASSWORD",
        "role": UserRole.USER,
    },
]


class SeedPasswords(BaseSettings):
    """The two passwords, from the environment or `.env`."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    DEMO_ADMIN_PASSWORD: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=128)
    DEMO_USER_PASSWORD: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=128)

    @field_validator("*")
    @classmethod
    def _same_rules_as_registration(cls, value: str) -> str:
        return RegisterRequest.validate_password_strength(value)


def load_passwords() -> SeedPasswords:
    """Return both passwords, or stop and name the setting that is wrong."""
    try:
        return SeedPasswords()
    except ValidationError as error:
        # Only the setting and the rule. The error itself can hold the password.
        problems = "\n".join(f"  {item['loc'][0]}: {item['msg']}" for item in error.errors())
    raise SystemExit(f"Nothing was changed. Correct these settings first:\n{problems}")


async def seed_demo_users() -> None:
    passwords = load_passwords()
    password_service = PasswordService()

    async with AsyncSessionLocal() as session:
        users = UserRepository(session)

        for account in DEMO_ACCOUNTS:
            password_hash = password_service.hash_password(getattr(passwords, account["password_setting"]))
            existing = await users.get_by_email(account["email"])

            if existing is not None:
                existing.full_name = account["full_name"]
                existing.password_hash = password_hash
                existing.role = account["role"]
                existing.is_active = True
                existing.is_verified = True
                existing.is_demo = True
                await session.flush()
                print(f"Updated existing demo account: {account['email']} ({account['role'].value})")
                continue

            new_user = User(
                full_name=account["full_name"],
                email=account["email"],
                password_hash=password_hash,
                role=account["role"],
                is_active=True,
                is_verified=True,
                is_demo=True,
            )
            await users.create(new_user)
            print(f"Created demo account: {account['email']} ({account['role'].value})")

        await session.commit()

    print("\nDemo accounts ready. Each password is the one from its setting:")
    for account in DEMO_ACCOUNTS:
        print(f"  {account['role'].value:<6} -> {account['email']} ({account['password_setting']})")


if __name__ == "__main__":
    asyncio.run(seed_demo_users())
