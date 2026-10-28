"""Database down (simulated with a port nothing listens on): /health still answers,
/ready and every endpoint that needs the database answer 503 SERVICE_UNAVAILABLE."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from quote_api.config import load_settings
from quote_api.main import create_app
from tests.api.conftest import CUSTOMER_4711, body

pytestmark = pytest.mark.api


@pytest.fixture
def down() -> TestClient:
    settings = load_settings(
        postgres_port=1, api={"pool_timeout_seconds": 1, "pool_min_size": 1, "pool_max_size": 1}
    )
    with TestClient(create_app(settings)) as client:
        yield client


def test_database_down(down):
    assert down.get("/health").status_code == 200
    for r in (
        down.get("/ready"),
        down.get("/api/v1/quotes", headers=CUSTOMER_4711),
        down.post("/api/v1/quotes", json=body(), headers=CUSTOMER_4711),
        down.get("/api/v1/postcodes/20457"),
    ):
        assert r.status_code == 503, r.text
        assert r.json()["errors"][0]["code"] == "SERVICE_UNAVAILABLE"
        assert "Traceback" not in r.text and "psycopg" not in r.text
