"""Create the sample accounts that the shared demo admin can manage.

Creates eight accounts, or puts them back to their first state. It touches
no other account. Nobody can sign in to them: their passwords are random
and are not kept.

Needs migration 0005. Usage (from the `backend/` directory, with
DATABASE_URL pointing at the target database):

    python -m scripts.seed_sample_accounts
"""

import asyncio
import secrets

from app.database.session import AsyncSessionLocal
from app.models.enums import UserRole
from app.models.refresh_token import RefreshToken  # noqa: F401 -- `User` refers to it by name
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.services.password_service import PasswordService

# The names and the reserved example.com domain make clear that these are
# not real people.
SAMPLE_ACCOUNTS = [
    {
        "full_name": f"Sample User {number}",
        "email": f"sample.user{number}@example.com",
        "role": UserRole.USER,
        "is_active": number not in (3, 7),
        "is_verified": number != 5,
    }
    for number in range(1, 9)
]


async def seed_sample_accounts() -> None:
    passwords = PasswordService()

    async with AsyncSessionLocal() as session:
        users = UserRepository(session)

        for account in SAMPLE_ACCOUNTS:
            values = {
                **account,
                "is_demo": True,
                "password_hash": passwords.hash_password(secrets.token_urlsafe(32)),
            }
            existing = await users.get_by_email(account["email"])
            if existing is None:
                await users.create(User(**values))
                continue
            for field, value in values.items():
                setattr(existing, field, value)

        await session.commit()

    print(f"Sample accounts ready: {len(SAMPLE_ACCOUNTS)}")


if __name__ == "__main__":
    asyncio.run(seed_sample_accounts())
