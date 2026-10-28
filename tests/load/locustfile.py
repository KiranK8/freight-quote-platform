"""Locust users for the quote API load test (run with tests/load/run_load_test.py).

Every simulated user is a logged-in customer (4711 or 2250) who, with pauses of 0.5-2 s,
mixes: submit a request (new request_id each time), read one of their quotes, list their
quotes and look up postcodes - the traffic of the phase 10 website. Runs against the API
container on freight_test with the test clock 2026-11-02 and raised rate limits.
"""

from __future__ import annotations

import json
import random
import uuid
from pathlib import Path

from locust import HttpUser, between, task

from common.config import load_env
from common.keycloak import ca_file, password_token

REQUESTS = Path(__file__).resolve().parents[1] / "acceptance" / "requests"
BODIES = {
    "4711": [
        json.loads((REQUESTS / f"{c}.json").read_text(encoding="utf-8"))
        for c in ("REQ-0001", "REQ-0002", "REQ-0008")
    ],
    "2250": [json.loads((REQUESTS / "REQ-0004.json").read_text(encoding="utf-8"))],
}
POSTCODES = ["20457", "80331", "10115", "50667", "60311", "70173", "01067", "24103"]


class Customer(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self) -> None:
        self.customer = random.choice(["4711", "4711", "2250"])
        # phase 11: through Caddy over HTTPS with a real Keycloak token (lives 5 minutes,
        # longer than the test); Caddy's root certificate checks the connection
        self.client.verify = ca_file()
        token = password_token(
            f"kunde{self.customer}", load_env()["KEYCLOAK_TEST_PASSWORD"], self.host
        )
        self.headers = {"Authorization": f"Bearer {token}"}
        self.quotes: list[str] = []

    @task(3)
    def submit(self) -> None:
        body = {**random.choice(BODIES[self.customer]), "request_id": str(uuid.uuid4())}
        with self.client.post("/api/v1/quotes", json=body, headers=self.headers,
                              name="POST /quotes", catch_response=True) as r:  # fmt: skip
            if r.status_code == 201:
                self.quotes += [o["quote_number"] for o in r.json()["options"]]
                r.success()
            elif r.status_code == 429:
                r.success()  # expected protection, counted separately
            else:
                r.failure(f"HTTP {r.status_code}")

    @task(3)
    def get_quote(self) -> None:
        if self.quotes:
            self.client.get(
                f"/api/v1/quotes/{random.choice(self.quotes)}",
                headers=self.headers,
                name="GET /quotes/{quote_no}",
            )

    @task(2)
    def list_quotes(self) -> None:
        self.client.get("/api/v1/quotes?limit=20", headers=self.headers, name="GET /quotes")

    @task(4)
    def postcode(self) -> None:
        self.client.get(
            f"/api/v1/postcodes/{random.choice(POSTCODES)}", name="GET /postcodes/{plz}"
        )
