"""Alembic environment configuration.

Runs migrations using the same async SQLAlchemy engine configuration and
`DATABASE_URL` as the running application (see `app.core.settings`), so
migrations never drift from the app's own database configuration.
"""

import asyncio
import logging
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.settings import get_settings
from app.database.base import Base
from app.models import prediction_history, refresh_token, user  # noqa: F401  (register models on Base.metadata)
from app.models import chat_message, knowledge_embedding  # noqa: F401  (Phase 11 — LLM + RAG)

config = context.config

_settings = get_settings()
config.set_main_option("sqlalchemy.url", _settings.DATABASE_URL)

# The server also runs these migrations while it starts. It has set up its log by
# then, and `fileConfig` would replace that log and switch off the app's loggers.
if config.config_file_name is not None and not logging.getLogger().handlers:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode, emitting SQL without a live connection."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Configure the migration context against a live connection and run it."""
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations in 'online' mode using an async engine."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
