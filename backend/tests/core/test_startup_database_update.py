"""A server must not start on old tables, and its log must survive the update."""

import asyncio
import logging
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.settings import Settings
from app.lifecycle import startup

BACKEND = Path(__file__).resolve().parents[2]


@pytest.fixture
def start(monkeypatch):
    """Run the start-up step with a chosen environment and database."""

    def _start(*, production, connection=None, update=None):
        monkeypatch.setattr(Settings, "is_production", property(lambda _: production))
        monkeypatch.setattr(startup, "check_database_connection", AsyncMock(side_effect=connection))
        monkeypatch.setattr("alembic.command.upgrade", MagicMock(side_effect=update))
        monkeypatch.setattr(startup, "get_ai_runtime_manager", MagicMock(side_effect=RuntimeError("no models here")))
        asyncio.run(startup.run_startup())

    return _start


def test_production_stops_when_the_update_fails(start):
    with pytest.raises(RuntimeError, match="column is missing"):
        start(production=True, update=RuntimeError("column is missing"))


def test_production_stops_when_the_update_could_not_run(start):
    with pytest.raises(OSError, match="no database"):
        start(production=True, connection=OSError("no database"))


def test_production_stops_when_the_update_files_are_missing(monkeypatch, tmp_path):
    from alembic.util import CommandError

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Settings, "is_production", property(lambda _: True))
    monkeypatch.setattr(startup, "check_database_connection", AsyncMock())
    monkeypatch.setattr(startup, "get_ai_runtime_manager", MagicMock(side_effect=RuntimeError("no models here")))
    with pytest.raises(CommandError):
        asyncio.run(startup.run_startup())


@pytest.mark.parametrize("failure", ["connection", "update"])
def test_development_still_starts_without_a_database(start, failure, caplog):
    with caplog.at_level(logging.INFO):
        start(production=False, **{failure: OSError("no database")})

    assert "Application startup completed" in caplog.text


def test_a_successful_update_starts_the_server(start, caplog):
    with caplog.at_level(logging.INFO):
        start(production=True)

    assert "Database migrations applied successfully" in caplog.text
    assert "Application startup completed" in caplog.text


def test_the_log_continues_after_the_real_update_step():
    """Runs the real `alembic/env.py`. It sets up its log before it needs the database."""
    script = """
import asyncio
from unittest.mock import AsyncMock, MagicMock
from app.lifecycle import startup
startup.check_database_connection = AsyncMock()
startup.get_ai_runtime_manager = MagicMock(side_effect=RuntimeError("no models here"))
asyncio.run(startup.run_startup())
"""
    unreachable = "postgresql+asyncpg://nobody@127.0.0.1:1/nothing"
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND,
        env={**os.environ, "APP_ENV": "development", "DATABASE_URL": unreachable, "PYTHONPATH": "."},
        capture_output=True,
        text=True,
        timeout=120,
    )

    output = result.stdout + result.stderr
    assert "Database connection verified successfully" in output, output
    assert "Application startup completed" in output, output
