"""Fixtures for the database integration tests (marker "db").

Every test runs inside a transaction that is always rolled back, so the database is
left exactly as it was. If the database is not running, the tests are skipped.
"""

import contextlib
from collections.abc import Callable, Iterator

import psycopg
import pytest

from common.config import load_env
from common.db import DatabaseUnavailable, connect

# Login user -> .env key of its password
LOGIN_USERS = {
    "ingest_writer": "INGEST_PASSWORD",
    "dbt_runner": "DBT_PASSWORD",
    "api_user": "API_PASSWORD",
    "report_reader": "REPORT_PASSWORD",
}


# Set after the first failed connection, so later tests skip at once instead of
# each waiting for its own connection attempt to fail.
_unreachable: str | None = None


def open_or_skip(user: str | None = None, password: str | None = None) -> psycopg.Connection:
    """Connect, or skip the test with a clear message if the database is not reachable."""
    global _unreachable
    if _unreachable is None:
        try:
            return connect(user=user, password=password, autocommit=True)
        except DatabaseUnavailable as exc:
            _unreachable = str(exc).splitlines()[0]
    pytest.skip(f"Database not reachable, start it with 'docker compose up -d'. {_unreachable}")


@contextlib.contextmanager
def rolled_back(conn: psycopg.Connection) -> Iterator[psycopg.Connection]:
    """Run everything in one transaction that is always rolled back, then close."""
    try:
        with conn.transaction(force_rollback=True):
            yield conn
    finally:
        conn.close()


@pytest.fixture
def admin_db() -> Iterator[psycopg.Connection]:
    """Connection as the admin user; all changes are rolled back after the test."""
    with rolled_back(open_or_skip()) as conn:
        yield conn


@pytest.fixture
def user_db() -> Iterator[Callable[[str], psycopg.Connection]]:
    """Factory: user_db("api_user") gives a rolled-back connection as that login user."""
    env = load_env()
    with contextlib.ExitStack() as stack:

        def open_as(user: str) -> psycopg.Connection:
            conn = open_or_skip(user, env[LOGIN_USERS[user]])
            return stack.enter_context(rolled_back(conn))

        yield open_as
