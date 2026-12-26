"""Corrected texts about OncoVision replace the ones stored earlier.

Uses SQLite, which stores the vectors as text. Search is not covered here.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.models.knowledge_embedding import KnowledgeEmbedding
from app.rag.ingestion import OWN_KNOWLEDGE_FOLDER as KNOWLEDGE
from app.rag.ingestion import DocumentIngestionPipeline, sync_own_knowledge
from tests.api.test_access_ends_at_sign_out import AsyncSessionView

OLD_CLAIM = "up to 99.99% ensemble accuracy"


@pytest.fixture
def database():
    engine = create_engine("sqlite://")
    columns = ", ".join(column.name for column in KnowledgeEmbedding.__table__.columns)
    with Session(engine, expire_on_commit=False) as session:
        session.execute(text(f"CREATE TABLE knowledge_embeddings ({columns})"))
        session.commit()
        yield session


@pytest.fixture
def embeddings():
    async def vectors(texts):
        return [[0.1] * 768 for _ in texts]

    return MagicMock(get_embeddings=AsyncMock(side_effect=vectors))


def stored(database) -> list[KnowledgeEmbedding]:
    database.expire_all()
    return list(database.scalars(select(KnowledgeEmbedding)))


def store_old_texts(database, embeddings, folder):
    """Fill the database the way an earlier release did: other wording, and longer texts."""
    for file in KNOWLEDGE.rglob("*.md"):
        copy = folder / file.relative_to(KNOWLEDGE)
        copy.parent.mkdir(parents=True, exist_ok=True)
        content = file.read_text(encoding="utf-8")
        if copy.parent.name in ("platform_info", "developer_info"):
            title, rest = content.split("\n", 1)
            content = f"{title}\n\n{OLD_CLAIM}.\n{rest}\n\n## More\n\n" + "Old text. " * 400
        copy.write_text(content, encoding="utf-8")
    pipeline = DocumentIngestionPipeline(embedding_service=embeddings)
    asyncio.run(pipeline.ingest_directory(folder, AsyncSessionView(database)))
    assert any(OLD_CLAIM in row.content for row in stored(database))
    embeddings.get_embeddings.reset_mock()


def test_old_texts_are_replaced(database, embeddings, tmp_path):
    store_old_texts(database, embeddings, tmp_path)

    asyncio.run(sync_own_knowledge(AsyncSessionView(database), embeddings))

    rows = stored(database)
    assert not [row for row in rows if OLD_CLAIM in row.content or "Old text." in row.content]
    assert {row.topic for row in rows} >= {"platform_info", "developer_info"}
    assert embeddings.get_embeddings.await_count == 3  # only the three changed files


def test_a_second_start_changes_nothing(database, embeddings):
    asyncio.run(sync_own_knowledge(AsyncSessionView(database), embeddings))
    before = {row.id: row.content for row in stored(database)}
    embeddings.get_embeddings.reset_mock()

    asyncio.run(sync_own_knowledge(AsyncSessionView(database), embeddings))

    assert {row.id: row.content for row in stored(database)} == before
    embeddings.get_embeddings.assert_not_awaited()


def test_a_failure_is_not_reported_as_success(database, embeddings, monkeypatch):
    embeddings.get_embeddings.side_effect = RuntimeError("no quota")

    log = MagicMock()
    monkeypatch.setattr("app.rag.ingestion.logger", log)

    asyncio.run(sync_own_knowledge(AsyncSessionView(database), embeddings))

    assert "could not be stored" in log.error.call_args.args[0]
    log.info.assert_not_called()


def test_start_up_replaces_texts_that_are_already_stored(monkeypatch):
    """Before, start-up skipped this step as soon as any old text was stored."""
    from app.lifecycle import startup

    synced = AsyncMock()
    session = MagicMock(scalar=AsyncMock(return_value="an old row"))
    opened = MagicMock(__aenter__=AsyncMock(return_value=session), __aexit__=AsyncMock(return_value=False))
    monkeypatch.setattr("app.database.session.AsyncSessionLocal", lambda: opened)
    monkeypatch.setattr("app.rag.ingestion.sync_own_knowledge", synced)
    monkeypatch.setattr("app.llm.client.get_gemini_client", MagicMock())
    monkeypatch.setattr("alembic.command.upgrade", MagicMock())
    monkeypatch.setattr(startup, "check_database_connection", AsyncMock())
    monkeypatch.setattr(startup, "get_ai_runtime_manager", MagicMock(side_effect=RuntimeError("no models")))
    monkeypatch.setattr(startup.settings, "AUTO_INGEST_ON_STARTUP", True)
    monkeypatch.setattr(startup.settings, "GOOGLE_API_KEY", "made-up")

    asyncio.run(startup.run_startup())

    synced.assert_awaited_once()
