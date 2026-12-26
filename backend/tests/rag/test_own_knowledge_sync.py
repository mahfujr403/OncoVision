"""The stored texts of the assistant follow the files, also when an earlier release stored them.

Uses SQLite, which stores the vectors as text. Search is not covered here.
"""

import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.models.knowledge_embedding import KnowledgeEmbedding
from app.rag.ingestion import OWN_KNOWLEDGE_FOLDER as KNOWLEDGE
from app.rag.ingestion import DocumentIngestionPipeline, sync_knowledge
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

    asyncio.run(sync_knowledge(AsyncSessionView(database), embeddings))

    rows = stored(database)
    assert not [row for row in rows if OLD_CLAIM in row.content or "Old text." in row.content]
    assert {row.topic for row in rows} >= {"platform_info", "developer_info"}
    assert embeddings.get_embeddings.await_count == 3 + 40  # the three changed files, and the medical ones


def test_a_second_start_changes_nothing(database, embeddings):
    asyncio.run(sync_knowledge(AsyncSessionView(database), embeddings))
    before = {row.id: row.content for row in stored(database)}
    embeddings.get_embeddings.reset_mock()

    asyncio.run(sync_knowledge(AsyncSessionView(database), embeddings))

    assert {row.id: row.content for row in stored(database)} == before
    embeddings.get_embeddings.assert_not_awaited()


def test_a_failure_is_not_reported_as_success(database, embeddings, monkeypatch):
    embeddings.get_embeddings.side_effect = RuntimeError("no quota")

    log = MagicMock()
    monkeypatch.setattr("app.rag.ingestion.logger", log)

    asyncio.run(sync_knowledge(AsyncSessionView(database), embeddings))

    assert "could not be stored" in log.error.call_args.args[0]
    log.info.assert_not_called()


def prepare_start_up(monkeypatch, synced):
    from app.lifecycle import startup

    session = MagicMock(scalar=AsyncMock(return_value="an old row"))
    opened = MagicMock(__aenter__=AsyncMock(return_value=session), __aexit__=AsyncMock(return_value=False))
    monkeypatch.setattr("app.database.session.AsyncSessionLocal", lambda: opened)
    monkeypatch.setattr("app.rag.ingestion.sync_knowledge", synced)
    monkeypatch.setattr("app.llm.client.get_gemini_client", MagicMock())
    monkeypatch.setattr("alembic.command.upgrade", MagicMock())
    monkeypatch.setattr(startup, "check_database_connection", AsyncMock())
    monkeypatch.setattr(startup, "get_ai_runtime_manager", MagicMock(side_effect=RuntimeError("no models")))
    monkeypatch.setattr(startup.settings, "AUTO_INGEST_ON_STARTUP", True)
    monkeypatch.setattr(startup.settings, "GOOGLE_API_KEY", "made-up")


def test_start_up_replaces_texts_that_are_already_stored(monkeypatch):
    """Before, start-up skipped this step as soon as any old text was stored."""
    from app.lifecycle import startup

    synced = AsyncMock()
    prepare_start_up(monkeypatch, synced)

    async def start():
        await startup.run_startup()
        await startup.knowledge_task

    asyncio.run(start())

    synced.assert_awaited_once()


def test_start_up_does_not_wait_for_the_texts(monkeypatch):
    """Loading them takes many Gemini requests. The server must answer in the meantime."""
    from app.lifecycle import startup

    started = asyncio.Event()

    async def never_ends(*_):
        started.set()
        await asyncio.Event().wait()

    prepare_start_up(monkeypatch, never_ends)

    async def start():
        await asyncio.wait_for(startup.run_startup(), timeout=5)
        await asyncio.wait_for(started.wait(), timeout=5)

    asyncio.run(start())


def test_texts_are_never_stored_with_another_embedding_model():
    """Search compares vectors of one model only, so a fallback model would make a text impossible to find."""
    from app.llm.client import GeminiClient
    from app.rag.embeddings import EmbeddingService

    used = []

    async def refuse(model, **_):
        used.append(model)
        raise RuntimeError("404 not available")

    client = GeminiClient.__new__(GeminiClient)
    client.client = MagicMock()
    client.client.aio.models.embed_content = refuse

    with pytest.raises(RuntimeError):
        asyncio.run(EmbeddingService(client).get_embeddings(["a text"]))

    assert used == ["gemini-embedding-2"]


def store_live_texts(database):
    """The rows of the live database on 2026-12-25: old ids, and fields that the loader always fills are empty."""
    for topic, domain in (("colon_cancer", "colon"), ("lung_cancer", "lung"), ("platform_info", "platform_info")):
        database.add(
            KnowledgeEmbedding(
                id=uuid.uuid4(),
                content=f"{OLD_CLAIM} {topic}",
                source=f"knowledge_base\\{topic}\\overview.md",
                topic=topic,
                domain=domain,
                document_id=f"{topic}_0",
                chunk_index=0,
                embedding=[0.1] * 768,
            )
        )
    database.commit()


def test_texts_of_the_first_release_are_removed(database, embeddings):
    store_live_texts(database)

    asyncio.run(sync_knowledge(AsyncSessionView(database), embeddings))

    assert not [row.document_id for row in stored(database) if OLD_CLAIM in row.content]


def test_the_medical_texts_are_loaded(database, embeddings):
    asyncio.run(sync_knowledge(AsyncSessionView(database), embeddings))

    sources = {row.source.split("/")[0] for row in stored(database)}
    assert sources >= {"01_colon", "02_lung", "04_comparisons", "06_safety", "colon_cancer", "platform_info"}


def test_old_texts_stay_until_every_file_is_stored(database, embeddings):
    """Otherwise a failure would leave the assistant without any text on a subject."""
    store_live_texts(database)
    works = embeddings.get_embeddings.side_effect
    calls = 0

    async def runs_out(texts):
        nonlocal calls
        calls += 1
        if calls > 20:
            raise RuntimeError("no quota")
        return await works(texts)

    embeddings.get_embeddings.side_effect = runs_out
    asyncio.run(sync_knowledge(AsyncSessionView(database), embeddings))
    assert len([row for row in stored(database) if OLD_CLAIM in row.content]) == 3

    # The next start stores only what is missing, and then removes the old texts
    embeddings.get_embeddings = AsyncMock(side_effect=works)
    asyncio.run(sync_knowledge(AsyncSessionView(database), embeddings))
    assert not [row for row in stored(database) if OLD_CLAIM in row.content]
    assert embeddings.get_embeddings.await_count == 51 - 20


def test_a_missing_medical_folder_keeps_the_old_texts(database, embeddings, monkeypatch):
    store_live_texts(database)
    monkeypatch.setattr("app.rag.ingestion.resolve_corpus_path", MagicMock(side_effect=FileNotFoundError("gone")))

    asyncio.run(sync_knowledge(AsyncSessionView(database), embeddings))

    assert len([row for row in stored(database) if OLD_CLAIM in row.content]) == 3
