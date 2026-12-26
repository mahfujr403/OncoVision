"""The integration tests may only erase a database that is clearly theirs. No database needed."""

import pytest

from tests.integration.database_guard import (
    MARKER_SCHEMA,
    UnsafeDatabaseError,
    check_address,
    check_contents,
    check_identity,
)

HOST = "ep-example.neon.tech"
REMOTE = f"postgresql+asyncpg://tester@{HOST}/oncovision_test?ssl=require"
KNOWN = {"users", "alembic_version"}
ROLE = "tester"


def test_accepts_a_local_test_database() -> None:
    check_address({"TEST_DATABASE_URL": "postgresql+asyncpg://postgres@127.0.0.1/oncovision_test"})


def test_accepts_a_remote_test_database_named_twice() -> None:
    check_address({"TEST_DATABASE_URL": REMOTE, "TEST_DATABASE_HOST": HOST})


@pytest.mark.parametrize(
    ("url", "extra"),
    [
        ("postgresql+asyncpg://postgres@localhost/oncovision", {}),
        (REMOTE.replace("oncovision_test", "oncovision_browser_test"), {"TEST_DATABASE_HOST": HOST}),
        (REMOTE, {}),
        (REMOTE, {"TEST_DATABASE_HOST": "ep-other.neon.tech"}),
        (REMOTE.replace("oncovision_test", "neondb"), {"TEST_DATABASE_HOST": HOST}),
        (REMOTE.replace("?ssl=require", ""), {"TEST_DATABASE_HOST": HOST}),
        (REMOTE, {"TEST_DATABASE_HOST": HOST, "DATABASE_URL": REMOTE}),
        (
            REMOTE.replace("ep-example.", "ep-example-pooler."),
            {"TEST_DATABASE_HOST": "ep-example-pooler.neon.tech"},
        ),
    ],
    ids=["name", "browser-database", "host-missing", "host-differs", "remote-name", "no-ssl", "app-database", "pooled"],
)
def test_refuses_an_unsafe_address(url, extra) -> None:
    with pytest.raises(UnsafeDatabaseError):
        check_address({"TEST_DATABASE_URL": url, **extra})


EXPECTED = {"TEST_NEON_PROJECT_ID": "project-a", "TEST_DATABASE_OWNER": ROLE}
FOUND = {"database": "oncovision_test", "owner": ROLE, "role": ROLE, "neon_project": "project-a"}


def test_accepts_the_expected_server() -> None:
    check_identity(EXPECTED, **FOUND)
    check_identity({}, **{**FOUND, "neon_project": None})


@pytest.mark.parametrize(
    ("environment", "found"),
    [
        (EXPECTED, {"database": "neondb"}),
        (EXPECTED, {"neon_project": "project-b"}),
        (EXPECTED, {"neon_project": None}),
        ({}, {}),
        (EXPECTED, {"owner": "someone_else"}),
    ],
    ids=["database", "other-project", "not-neon", "project-not-named", "owner"],
)
def test_refuses_an_unexpected_server(environment, found) -> None:
    with pytest.raises(UnsafeDatabaseError):
        check_identity(environment, **{**FOUND, **found})


def test_accepts_an_empty_database_and_one_used_before() -> None:
    check_contents({"public"}, {}, KNOWN, ROLE)
    check_contents({"public", MARKER_SCHEMA}, dict.fromkeys(KNOWN, ROLE), KNOWN, ROLE)


@pytest.mark.parametrize(
    ("schemas", "owners"),
    [
        ({"public"}, {"users": ROLE}),
        ({"public", "billing"}, {}),
        ({"public", MARKER_SCHEMA}, {"users": ROLE, "customers": ROLE}),
        ({"public", MARKER_SCHEMA, "billing"}, {}),
        ({"public", MARKER_SCHEMA}, {"users": "someone_else"}),
    ],
    ids=["no-marker", "schema-without-marker", "extra-table", "extra-schema", "other-owner"],
)
def test_refuses_unexpected_contents(schemas, owners) -> None:
    with pytest.raises(UnsafeDatabaseError):
        check_contents(schemas, owners, KNOWN, ROLE)
