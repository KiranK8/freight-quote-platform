"""Fixtures of the quote API tests (marker "api"): everything on the test database.

client      the app in-process (FastAPI TestClient) on freight_test as api_user, inside one
            transaction that is rolled back after the test; fixed clock 2026-11-02; the
            real rate limits of config/api.yaml (each test gets fresh counters)
admin_client the same as the admin user (tests that change reference data, rolled back)
The development database is never touched. freight_test is created by
scripts/create_test_db.py; without it the tests are skipped with that hint.
"""

from __future__ import annotations

import contextlib
import json
import uuid
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from common.config import load_env
from common.db import DatabaseUnavailable, connect
from quote_api.clock import Clock
from quote_api.config import load_settings
from quote_api.main import create_app

ROOT = Path(__file__).resolve().parents[2]
REQUESTS = ROOT / "tests" / "acceptance" / "requests"
TEST_DB = "freight_test"
TODAY = date(2026, 11, 2)
CUSTOMER_4711 = {"X-Dev-User": "dev-customer-4711"}
CUSTOMER_2250 = {"X-Dev-User": "dev-customer-2250"}
BLOCKED = {"X-Dev-User": "dev-customer-blocked"}
ANALYST = {"X-Dev-User": "dev-analyst"}
ADMIN = {"X-Dev-User": "dev-admin"}
GUEST = {"X-Dev-Captcha": "passed"}


def body(case: str = "REQ-0001", **changes) -> dict:
    """A request body of the acceptance set with a fresh request_id."""
    data = json.loads((REQUESTS / f"{case}.json").read_text(encoding="utf-8"))
    data["request_id"] = str(uuid.uuid4())
    data.update(changes)
    return data


def api_settings(**api):
    return load_settings(postgres_db=TEST_DB, api={"build_check_seconds": 0, **api})


def open_test_db(user: str | None = None, password: str | None = None) -> psycopg.Connection:
    try:
        return connect(user=user, password=password, dbname=TEST_DB, autocommit=True)
    except DatabaseUnavailable as exc:
        pytest.skip(f"Database not reachable: {str(exc).splitlines()[0]}")
    except psycopg.OperationalError:
        pytest.skip("Test database missing: run 'python scripts/create_test_db.py'")


@contextlib.contextmanager
def app_on(conn: psycopg.Connection, settings=None) -> Iterator[TestClient]:
    @contextlib.contextmanager
    def shared() -> Iterator[psycopg.Connection]:
        yield conn

    app = create_app(settings or api_settings(), clock=Clock(fixed=TODAY), db_source=shared)
    with conn.transaction(force_rollback=True), TestClient(app) as client:
        yield client


@pytest.fixture
def client() -> Iterator[TestClient]:
    env = load_env()
    conn = open_test_db("api_user", env["API_PASSWORD"])
    try:
        with app_on(conn) as c:
            yield c
    finally:
        conn.close()


@pytest.fixture
def admin_client() -> Iterator[TestClient]:
    conn = open_test_db()
    try:
        with app_on(conn) as c:
            yield c
    finally:
        conn.close()


def set_today(client: TestClient, day: date) -> None:
    client.app.state.clock = Clock(fixed=day)


def submit(client: TestClient, data: dict, headers: dict) -> dict:
    r = client.post("/api/v1/quotes", json=data, headers=headers)
    assert r.status_code in (200, 201), r.text
    return r.json()
