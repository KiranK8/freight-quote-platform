"""Tests against the running API container on freight_test (marker "live").

Start it first (PowerShell):
    python scripts/create_test_db.py
    $env:API_POSTGRES_DB = "freight_test"; $env:API_FIXED_TODAY = "2026-11-02"
    docker compose up -d api
Requests are committed in freight_test (never in the development database).
"""

from __future__ import annotations

import os
import threading

import httpx
import pytest

from common.config import load_env
from tests.api.conftest import CUSTOMER_4711, body, open_test_db

pytestmark = pytest.mark.live
BASE = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000")


@pytest.fixture(scope="module")
def api() -> httpx.Client:
    with httpx.Client(base_url=BASE, timeout=30) as client:
        try:
            ready = client.get("/ready")
        except httpx.HTTPError:
            pytest.skip(f"API not running at {BASE} (docker compose up -d api)")
        if ready.status_code != 200:
            pytest.skip(f"API at {BASE} not ready: {ready.status_code}")
        today = client.get("/api/v1/admin/status", headers={"X-Dev-User": "dev-admin"})
        if today.json().get("today") != "2026-11-02":
            pytest.skip("API not on the test clock (API_FIXED_TODAY=2026-11-02)")
        yield client


def test_two_identical_requests_at_the_same_moment_give_one_quote(api):
    data = body()
    barrier = threading.Barrier(2)
    answers: list[httpx.Response] = []

    def send() -> None:
        with httpx.Client(base_url=BASE, timeout=30) as own:
            barrier.wait()
            answers.append(own.post("/api/v1/quotes", json=data, headers=CUSTOMER_4711))

    threads = [threading.Thread(target=send) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    codes = sorted(a.status_code for a in answers)
    assert codes == [200, 201], [a.text for a in answers]
    numbers = {a.json()["options"][0]["quote_number"] for a in answers}
    assert len(numbers) == 1
    replay = next(a for a in answers if a.status_code == 200)
    assert replay.headers["Idempotent-Replay"] == "true"
    env = load_env()
    with open_test_db("api_user", env["API_PASSWORD"]) as conn:
        rows = conn.execute(
            "SELECT count(*) FROM quote.rfq WHERE request_id = %s", (data["request_id"],)
        ).fetchone()[0]
        quotes = conn.execute(
            "SELECT count(*) FROM quote.quote AS q JOIN quote.rfq AS r USING (rfq_id) "
            "WHERE r.request_id = %s",
            (data["request_id"],),
        ).fetchone()[0]
    assert (rows, quotes) == (1, 1)


def test_container_answers_with_security_headers(api):
    r = api.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "server" not in {k.lower() for k in r.headers}  # --no-server-header
