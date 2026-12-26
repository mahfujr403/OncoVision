"""Mark demo accounts

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-24

Adds ``users.is_demo`` (false for every account, including new
registrations) and marks every account whose sign-in is public: the two on
the website's login card and the two in ``scripts/seed_demo_users.py``.
An account that does not exist is skipped.

The backend applies this migration itself when it starts
(``app/lifecycle/startup.py``). The previous code ignores the new column,
so going back to that code does not need a downgrade.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(
        "UPDATE users SET is_demo = true "
        "WHERE lower(email) IN ("
        "'recruiter@gmail.com', 'user@gmail.com', "
        "'admin@oncovision.ai', 'user@oncovision.ai')"
    )


def downgrade() -> None:
    op.drop_column("users", "is_demo")
