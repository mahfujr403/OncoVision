"""Checks that the demo filter reaches the SQL, not only the test doubles."""

import asyncio

import pytest
from sqlalchemy.dialects import postgresql

from app.repositories.prediction_history_repository import SQLAlchemyPredictionHistoryRepository
from app.repositories.user_repository import UserRepository

HISTORY_ID = "11111111-1111-1111-1111-111111111111"


class RecordingSession:
    """Keeps each statement as PostgreSQL text and returns an empty result."""

    def __init__(self) -> None:
        self.sql: list[str] = []

    async def execute(self, statement):
        self.sql.append(str(statement.compile(dialect=postgresql.dialect())))
        return _EmptyResult()


class _EmptyResult:
    def scalars(self):
        return self

    def all(self) -> list:
        return []

    def first(self) -> None:
        return None

    def scalar_one(self) -> int:
        return 0


def _run_all(session: RecordingSession, demo_only: bool) -> list[str]:
    users = UserRepository(session)
    history = SQLAlchemyPredictionHistoryRepository(session)

    async def run() -> None:
        await users.list_users(limit=20, offset=0, demo_only=demo_only)
        await users.count_users(demo_only=demo_only)
        await history.list_all(limit=20, offset=0, demo_only=demo_only)
        await history.count_all(demo_only=demo_only)
        await history.get_by_id_unscoped(HISTORY_ID, demo_only=demo_only)

    asyncio.run(run())
    return session.sql


@pytest.mark.parametrize("demo_only", [True, False])
def test_filter_is_in_every_query_exactly_when_asked_for(demo_only: bool) -> None:
    statements = _run_all(RecordingSession(), demo_only)

    assert len(statements) == 5
    for sql in statements:
        assert ("users.is_demo IS true" in sql) is demo_only
