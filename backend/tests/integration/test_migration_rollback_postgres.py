"""Undo every migration on a real database, then apply them all again.

Uses the same disposable database and safety checks as the demo workspace tests.
"""

import pytest

from tests.integration.test_demo_workspace_postgres import (
    ACCOUNTS,
    DATABASE_URL,
    ENUM_TYPES,
    TABLES,
    _backend_command,
    _insert_account_like_the_previous_code,
    _marked,
    _reset_test_database,
    _sql,
    _verify_or_stop,
)

REVISIONS = ["0001", "0002", "0003", "0004", "0005"]

pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL is not set")


def _revision() -> str | None:
    rows = _sql("SELECT version_num FROM alembic_version")
    return rows[0][0] if rows else None


def _schema() -> set[tuple]:
    """Every column, index, constraint and enum value the migrations are responsible for."""
    return {
        tuple(row)
        for row in _sql(
            """
            SELECT 'column', c.relname::text, a.attname::text,
                   format_type(a.atttypid, a.atttypmod) || ' required=' || a.attnotnull
                   || ' default=' || coalesce(pg_get_expr(d.adbin, d.adrelid), '-')
            FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
            LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
            WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r'
              AND a.attnum > 0 AND NOT a.attisdropped
            UNION ALL
            SELECT 'index', tablename, indexname, indexdef FROM pg_indexes
            WHERE schemaname = 'public'
            UNION ALL
            SELECT 'constraint', conrelid::regclass::text, conname, pg_get_constraintdef(oid)
            FROM pg_constraint WHERE connamespace = 'public'::regnamespace AND conrelid <> 0
            UNION ALL
            SELECT 'enum', t.typname, e.enumlabel, e.enumsortorder::text
            FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
            WHERE t.typnamespace = 'public'::regnamespace
            """
        )
    }


def _nearest_topics() -> list[str]:
    """Store three vectors in the real table and search them by cosine distance."""
    for topic, axis in (("far", 3), ("near", 2), ("same", 1)):
        _sql(
            "INSERT INTO knowledge_embeddings (id, content, source, topic, chunk_index, embedding) "
            "SELECT gen_random_uuid(), 'text', 'test', CAST(:topic AS text), 0, "
            "array_agg(CASE WHEN i = CAST(:axis AS int) THEN 1.0 "
            "WHEN i = 1 AND CAST(:axis AS int) = 2 THEN 0.5 ELSE 0.0 END ORDER BY i)::vector(768) "
            "FROM generate_series(1, 768) i",
            topic=topic,
            axis=axis,
        )
    return [
        row[0]
        for row in _sql(
            "SELECT topic FROM knowledge_embeddings ORDER BY embedding <=> "
            "(SELECT array_agg(CASE WHEN i = 1 THEN 1.0 ELSE 0.0 END ORDER BY i)::vector(768) "
            "FROM generate_series(1, 768) i)"
        )
    ]


def test_every_migration_can_be_undone_and_applied_again() -> None:
    _reset_test_database()

    after_upgrade = {}
    for revision in REVISIONS:
        _backend_command("alembic", "upgrade", revision)
        after_upgrade[revision] = _schema()
    for email, role in ACCOUNTS.items():
        _insert_account_like_the_previous_code(email, role)
    print(f"\nREVISION before rollback: {_revision()}")
    assert _revision() == "0005"

    _verify_or_stop()
    differences = {}
    for revision in reversed(REVISIONS[:-1]):
        _backend_command("alembic", "downgrade", revision)
        assert _revision() == revision
        if _schema() != after_upgrade[revision]:
            differences[revision] = _schema() ^ after_upgrade[revision]
    assert differences == {}, "Undoing a migration left the schema different"

    _backend_command("alembic", "downgrade", "base")
    print(f"\nREVISION after rollback: {_revision()}")
    assert _revision() is None
    assert {row[1] for row in _schema()} == {"alembic_version"}
    assert not _sql(f"SELECT 1 FROM pg_type WHERE typname IN {tuple(ENUM_TYPES)}")

    _backend_command("alembic", "upgrade", "head")
    print(f"\nREVISION after reapplying: {_revision()}")
    assert _revision() == "0005"
    assert _schema() == after_upgrade["0005"]
    assert {row[1] for row in _schema() if row[0] == "column"} == set(TABLES)

    assert _sql("SELECT count(*) FROM pg_extension WHERE extname = 'vector'")[0][0] == 1
    assert _nearest_topics() == ["same", "near", "far"]

    _insert_account_like_the_previous_code("late@example.org", "user")
    assert _marked() == set()
