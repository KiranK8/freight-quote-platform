"""Tests against the running stack over HTTPS on freight_test (marker "live").

Everything goes through Caddy (https://localhost:8443) with real Keycloak tokens of the
"test-runner" client (dev realm import). Start the stack in test mode first (runbook,
"Tests against the containers"):
    python scripts/create_test_db.py
    $env:API_POSTGRES_DB = "freight_test"; $env:API_FIXED_TODAY = "2026-11-02"
    docker compose up -d
    python scripts/keycloak_dev_import.py
Requests are committed in freight_test (never in the development database).
"""

from __future__ import annotations

import io
import os
import threading
from decimal import Decimal
from pathlib import Path

import httpx
import pdfplumber
import pytest

from common.config import load_env
from common.dev_users import by_id
from common.keycloak import ca_file, password_token
from tests.api.conftest import body, open_test_db
from tests.api.test_documents import CASES, excel_total, headers_for

pytestmark = [
    pytest.mark.live,
    pytest.mark.filterwarnings("ignore::DeprecationWarning"),  # inside pycel
]
BASE = os.environ.get("STACK_URL", "https://localhost:8443")


def login(user_id: str) -> dict[str, str]:
    token = password_token(by_id(user_id).username, load_env()["KEYCLOAK_TEST_PASSWORD"], BASE)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def api() -> httpx.Client:
    try:
        verify = ca_file()
    except FileNotFoundError as exc:
        pytest.skip(str(exc))
    with httpx.Client(base_url=BASE, timeout=60, verify=verify) as client:
        try:
            ready = client.get("/api/ready")
        except httpx.HTTPError:
            pytest.skip(f"stack not running at {BASE} (docker compose up -d)")
        if ready.status_code != 200:
            pytest.skip(f"API at {BASE} not ready: {ready.status_code}")
        today = client.get("/api/v1/admin/status", headers=login("dev-admin"))
        if today.status_code != 200 or today.json().get("today") != "2026-11-02":
            pytest.skip("API not on freight_test with the test clock (API_FIXED_TODAY)")
        yield client


def real_headers(case: str) -> dict[str, str]:
    """The case's account with a real Keycloak token (guests: none)."""
    test_headers = headers_for(case)
    if "Authorization" not in test_headers:
        return {}
    spec = __import__("yaml").safe_load(
        (Path(__file__).resolve().parents[2] / "tests/acceptance/cases.yaml").read_text("utf-8")
    )
    found = next(c for c in spec["cases"] if c["id"] == case)
    return login(f"dev-customer-{found['auth']['customer_id']}")


def test_two_identical_requests_at_the_same_moment_give_one_quote(api):
    data = body()
    barrier = threading.Barrier(2)
    answers: list[httpx.Response] = []
    headers = login("dev-customer-4711")

    def send() -> None:
        with httpx.Client(base_url=BASE, timeout=60, verify=ca_file()) as own:
            barrier.wait()
            answers.append(own.post("/api/v1/quotes", json=data, headers=headers))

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


def test_https_entry_headers_and_redirect(api):
    site = api.get("/")
    assert site.headers["Strict-Transport-Security"] == "max-age=300"
    assert "frame-ancestors 'none'" in site.headers["Content-Security-Policy"]
    assert "server" not in {k.lower() for k in site.headers}
    health = api.get("/api/health")
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    plain = httpx.get("http://localhost:8080/request?x=1", follow_redirects=False)
    assert plain.status_code == 308
    assert plain.headers["Location"] == "https://localhost:8443/request?x=1"


def test_real_tokens_wrong_and_missing(api):
    assert api.get("/api/v1/quotes").status_code == 401
    bad = api.get("/api/v1/quotes", headers={"Authorization": "Bearer x.y.z"})
    assert bad.status_code == 401 and bad.json()["errors"][0]["code"] == "TOKEN_INVALID"
    assert api.get("/api/v1/quotes", headers=login("dev-customer-4711")).status_code == 200
    me = api.get("/api/v1/me", headers=login("dev-analyst")).json()
    assert me["role"] == "ANALYST"


def pdf_text(content: bytes) -> str:
    with pdfplumber.open(io.BytesIO(content)) as doc:
        return "\n".join(page.extract_text() or "" for page in doc.pages)


def money(value: str, lang: str) -> str:
    text = f"{Decimal(value):,.2f}"
    if lang == "de":
        text = text.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{text} EUR"


@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize("case", CASES)
def test_page_pdf_and_excel_show_the_same_totals(api, tmp_path, case, lang):
    headers = real_headers(case)
    answer = api.post("/api/v1/quotes", json=body(case), headers=headers)
    assert answer.status_code == 201, answer.text
    for option in answer.json()["options"]:
        if option.get("gross_eur") is None:
            continue
        if option.get("guest_link"):
            token = option["guest_link"].rsplit("/", 1)[1]
            base = f"/api/v1/guest/requests/{token}/quotes/{option['quote_number']}"
            page = next(
                o
                for o in api.get(f"/api/v1/guest/requests/{token}").json()["options"]
                if o["quote_number"] == option["quote_number"]
            )
        else:
            base = f"/api/v1/quotes/{option['quote_number']}"
            page = api.get(base, headers=headers).json()
        pdf = api.get(f"{base}/pdf?lang={lang}", headers=headers)
        xlsx = api.get(f"{base}/xlsx?lang={lang}", headers=headers)
        assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
        text = pdf_text(pdf.content)
        assert option["quote_number"] in text
        for key in ("net_eur", "vat_eur", "gross_eur"):
            assert money(page[key], lang) in text, (case, key, lang)
        total, _ = excel_total(xlsx.content, tmp_path)
        assert total == Decimal(page["gross_eur"]) == Decimal(option["gross_eur"])
