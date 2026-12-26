"""Checks that must pass before the integration tests erase a database."""

from collections.abc import Iterable, Mapping

from sqlalchemy import make_url
from sqlalchemy.engine import URL

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1"})
DATABASE_NAME = "oncovision_test"
MARKER_SCHEMA = "oncovision_disposable_test"


class UnsafeDatabaseError(RuntimeError):
    """The database may hold data that the tests must not erase."""


def check_address(environment: Mapping[str, str]) -> URL:
    """Return the test database address, or refuse it before any connection is made."""
    url = make_url(environment.get("TEST_DATABASE_URL", ""))
    if url.database != DATABASE_NAME:
        raise UnsafeDatabaseError(f"The database must be named {DATABASE_NAME}.")

    app_address = environment.get("DATABASE_URL")
    if app_address:
        app_url = make_url(app_address)
        if (url.host, url.database) == (app_url.host, app_url.database):
            raise UnsafeDatabaseError("DATABASE_URL points at the same database.")

    if url.host in LOCAL_HOSTS:
        return url
    if not url.host or url.host != environment.get("TEST_DATABASE_HOST"):
        raise UnsafeDatabaseError("TEST_DATABASE_HOST must name the same remote host.")
    if "-pooler." in url.host:
        raise UnsafeDatabaseError("Use the direct address. Migrations need a full session.")
    if url.query.get("ssl") not in {"require", "verify-ca", "verify-full"}:
        raise UnsafeDatabaseError("A remote database needs an encrypted connection (ssl=require).")
    return url


def check_identity(
    environment: Mapping[str, str], database: str, owner: str, role: str, neon_project: str | None
) -> None:
    """Compare what the connected server reports with what the caller expects.

    `neon_project` is None outside Neon. On Neon, TEST_NEON_PROJECT_ID is required.
    """
    if database != DATABASE_NAME:
        raise UnsafeDatabaseError("Connected to a different database.")
    if neon_project != environment.get("TEST_NEON_PROJECT_ID"):
        raise UnsafeDatabaseError("Connected to a different Neon project.")
    if owner != environment.get("TEST_DATABASE_OWNER", role):
        raise UnsafeDatabaseError("The database has a different owner.")


def check_contents(
    schemas: Iterable[str], owners: Mapping[str, str], known: Iterable[str], role: str
) -> None:
    """Refuse a database holding anything these tests did not create.

    `owners` maps each table and enum type to its owner. A database without
    the marker schema has never been used by the tests, so it must be empty.
    """
    schemas = set(schemas)
    unexpected = schemas - {"public", MARKER_SCHEMA}
    unexpected |= set(owners) - (set(known) if MARKER_SCHEMA in schemas else set())
    if unexpected:
        raise UnsafeDatabaseError(f"Unexpected contents: {', '.join(sorted(unexpected))}")
    if any(owner != role for owner in owners.values()):
        raise UnsafeDatabaseError("Some objects belong to another role.")
