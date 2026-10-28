"""Who may do what, idempotency, the error format and the protective headers."""

from __future__ import annotations

import json

import pytest

from quote_api import logs
from quote_api.config import ConfigurationError, load_settings
from tests.api.conftest import (
    ANALYST,
    BLOCKED,
    CUSTOMER_2250,
    CUSTOMER_4711,
    GUEST,
    body,
    submit,
)

pytestmark = [pytest.mark.api, pytest.mark.db]
FORBIDDEN_KEYS = {
    "cost_eur",
    "margin_pct",
    "history",
    "decision_reasons",
    "price_source",
    "contract_id",
    "tariff_id",
    "trace_summary",
    "unpriced_reasons",
}


def keys(node) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in keys(v)}
    return set()


def assert_error(r, status: int, code: str, field=None) -> dict:
    assert r.status_code == status, r.text
    data = r.json()
    assert data["schema_version"] == "1.5"
    item = next(e for e in data["errors"] if e["code"] == code)
    assert item["message_de"] and item["message_en"]
    if field is not None:
        assert item["field"] == field
    return data


# --- login and roles -------------------------------------------------------------------------


def test_health_and_ready(client):
    assert client.get("/health").json() == {"status": "ok"}
    ready = client.get("/ready")
    assert ready.status_code == 200 and ready.json()["database"] == "ok"


def test_401_without_login(client):
    assert_error(client.get("/api/v1/quotes"), 401, "LOGIN_REQUIRED")
    assert_error(client.get("/api/v1/analyst/queue"), 401, "LOGIN_REQUIRED")
    # the development login of phases 9-10 is gone: its header is simply ignored
    assert_error(
        client.get("/api/v1/quotes", headers={"X-Dev-User": "dev-admin"}), 401, "LOGIN_REQUIRED"
    )


def test_403_analyst_endpoint_as_customer_and_blocked_account(client):
    assert_error(client.get("/api/v1/analyst/queue", headers=CUSTOMER_4711), 403, "FORBIDDEN")
    assert_error(client.get("/api/v1/admin/status", headers=ANALYST), 403, "FORBIDDEN")
    assert_error(client.get("/api/v1/quotes", headers=BLOCKED), 403, "ACCOUNT_BLOCKED")
    assert_error(client.post("/api/v1/quotes", json=body(), headers=ANALYST), 403, "FORBIDDEN")


def test_404_for_another_customers_quote(client):
    quote = submit(client, body(), CUSTOMER_4711)["options"][0]["quote_number"]
    assert client.get(f"/api/v1/quotes/{quote}", headers=CUSTOMER_4711).status_code == 200
    assert_error(client.get(f"/api/v1/quotes/{quote}", headers=CUSTOMER_2250), 404, "NOT_FOUND")
    accept = client.post(
        f"/api/v1/quotes/{quote}/accept", json={"option": "STANDARD"}, headers=CUSTOMER_2250
    )
    assert_error(accept, 404, "NOT_FOUND")
    listed = client.get("/api/v1/quotes", headers=CUSTOMER_2250).json()["items"]
    assert quote not in {q["quote_number"] for q in listed}


def test_guest_token_right_and_wrong(client):
    answer = submit(client, body("REQ-0003"), GUEST)
    link = answer["options"][0]["guest_link"]
    token = link.rsplit("/", 1)[1]
    assert link == answer["guest_link"] and link.startswith("/guest/")  # one link per request
    found = client.get(f"/api/v1/guest/requests/{token}")
    assert found.status_code == 200 and found.json()["guest_link"] == link
    assert [o["gross_eur"] for o in found.json()["options"]] == ["636.45"]
    wrong = token[:8] + ("A" if token[8] != "A" else "B") + token[9:]  # same selector
    assert_error(client.get(f"/api/v1/guest/requests/{wrong}"), 404, "NOT_FOUND")
    assert_error(client.get(f"/api/v1/guest/requests/{'x' * 43}"), 404, "NOT_FOUND")
    assert not keys(found.json()) & FORBIDDEN_KEYS
    # an older per-option link still works and names the request's link (the site follows it)
    with client.app.state.db_source() as c:
        option_token = c.execute(
            "SELECT public_token FROM quote.quote WHERE quote_id = %s",
            (answer["options"][0]["quote_number"],),
        ).fetchone()[0]
    old = client.get(f"/api/v1/guest/quotes/{option_token}").json()
    assert old["guest_request_link"] == link and old["gross_eur"] == "636.45"


def test_guest_needs_no_captcha(client):
    # decision 119: no captcha; a guest needs only an e-mail (and is limited per IP)
    r = client.post("/api/v1/quotes", json=body("REQ-0003"))
    assert r.status_code == 201, r.text


def test_fixed_date_refused_in_production():
    with pytest.raises(ConfigurationError, match="fixed_today"):
        load_settings(app_env="prod", api={"fixed_today": "2026-11-02"})


# --- idempotency -------------------------------------------------------------------------------


def test_idempotent_replay_and_request_id_reused(client):
    data = body()
    first = client.post("/api/v1/quotes", json=data, headers=CUSTOMER_4711)
    assert first.status_code == 201 and "Idempotent-Replay" not in first.headers
    again = client.post("/api/v1/quotes", json=data, headers=CUSTOMER_4711)
    assert again.status_code == 200 and again.headers["Idempotent-Replay"] == "true"
    assert again.json() == first.json()
    changed = {**data, "customer_reference": "other"}
    reused = client.post("/api/v1/quotes", json=changed, headers=CUSTOMER_4711)
    err = assert_error(reused, 409, "REQUEST_ID_REUSED", "request_id")
    assert err["request_id"] == data["request_id"]
    other_customer = client.post("/api/v1/quotes", json=data, headers=CUSTOMER_2250)
    assert_error(other_customer, 409, "REQUEST_ID_REUSED")


def test_rejected_request_replays_its_errors(client):
    data = body(pickup={**body()["pickup"], "date": "2026-11-08"})  # a Sunday
    first = client.post("/api/v1/quotes", json=data, headers=CUSTOMER_4711)
    assert_error(first, 422, "PICKUP_NOT_WORKING_DAY", "pickup.date")
    again = client.post("/api/v1/quotes", json=data, headers=CUSTOMER_4711)
    assert again.status_code == 422 and again.headers["Idempotent-Replay"] == "true"


# --- error format, limits, headers -------------------------------------------------------------


def test_malformed_json_and_wrong_types(client):
    r = client.post(
        "/api/v1/quotes",
        content=b'{"request_id": "x", "pickup": {',
        headers={**CUSTOMER_4711, "Content-Type": "application/json"},
    )
    assert_error(r, 422, "BODY_INVALID_JSON")
    r = client.post(
        "/api/v1/quotes/Q-2026-000001/decline", json={"reason": "CHEAP"}, headers=CUSTOMER_4711
    )
    assert_error(r, 422, "FIELD_INVALID", "reason")
    r = client.get("/api/v1/quotes?limit=1000", headers=CUSTOMER_4711)
    assert_error(r, 422, "FIELD_INVALID", "query.limit")
    assert_error(client.get("/api/v1/nothing-here"), 404, "NOT_FOUND")
    assert_error(client.delete("/api/v1/quotes"), 405, "METHOD_NOT_ALLOWED")


def test_413_body_too_large(client):
    big = json.dumps({**body(), "notes": "x" * 300_000})
    r = client.post(
        "/api/v1/quotes",
        content=big.encode(),
        headers={**CUSTOMER_4711, "Content-Type": "application/json"},
    )
    assert_error(r, 413, "BODY_TOO_LARGE")


def test_429_with_retry_after(client):
    for _ in range(10):  # guest limit: 10/hour per IP (config/api.yaml)
        assert client.get(f"/api/v1/guest/quotes/{'x' * 43}").status_code == 404
    r = client.get(f"/api/v1/guest/quotes/{'x' * 43}")
    assert_error(r, 429, "RATE_LIMITED")
    assert 1 <= int(r.headers["Retry-After"]) <= 3600
    # a logged-in customer has their own counter
    assert client.get("/api/v1/quotes", headers=CUSTOMER_4711).status_code == 200


def test_postcode_lookup_limit(client):
    for _ in range(60):
        assert client.get("/api/v1/postcodes/20457").status_code == 200
    assert_error(client.get("/api/v1/postcodes/20457"), 429, "RATE_LIMITED")


def test_security_headers_and_request_id(client):
    r = client.get("/api/v1/postcodes/20457", headers={"X-Request-ID": "trace-123"})
    assert r.headers["X-Request-ID"] == "trace-123"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert r.headers["Content-Security-Policy"].startswith("default-src 'none'")
    assert r.headers["Cache-Control"] == "no-store"
    generated = client.get("/health").headers["X-Request-ID"]
    assert len(generated) == 32


def test_cors_allowed_and_refused_origin(client):
    preflight = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,authorization",
    }
    ok = client.options("/api/v1/quotes", headers={"Origin": "http://localhost:5173", **preflight})
    assert ok.status_code == 200
    assert ok.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    bad = client.options("/api/v1/quotes", headers={"Origin": "https://evil.example", **preflight})
    assert "Access-Control-Allow-Origin" not in bad.headers
    simple = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in simple.headers


def test_postcode_and_form_options(client):
    assert client.get("/api/v1/postcodes/80331").json()["city"] == "München"
    assert_error(client.get("/api/v1/postcodes/123"), 422, "POSTCODE_INVALID", "path.plz")
    assert_error(client.get("/api/v1/postcodes/00001"), 404, "POSTCODE_UNKNOWN")
    form = client.get("/api/v1/reference/form-options").json()
    assert form["today"] == "2026-11-02"
    assert form["earliest_pickup_date"] == "2026-11-03"
    assert [x["code"] for x in form["service_levels"]][0] == "STANDARD"
    assert {"EUP", "CARTON"} <= {p["code"] for p in form["packaging"]}


def test_customer_answers_never_show_internal_figures(client):
    shown = submit(client, body(), CUSTOMER_4711)["options"][0]["quote_number"]
    pending = submit(client, body("REQ-0004"), CUSTOMER_2250)["options"][0]
    assert pending["status"] == "PENDING_APPROVAL" and pending["gross_eur"] is None
    for headers, quote in ((CUSTOMER_4711, shown), (CUSTOMER_2250, pending["quote_number"])):
        detail = client.get(f"/api/v1/quotes/{quote}", headers=headers).json()
        listing = client.get("/api/v1/quotes", headers=headers).json()
        assert not (keys(detail) | keys(listing)) & FORBIDDEN_KEYS
        assert "MARGIN_BELOW_FLOOR" not in json.dumps(detail)
    waiting = client.get(f"/api/v1/quotes/{pending['quote_number']}", headers=CUSTOMER_2250).json()
    assert waiting["lines"] == [] and waiting["gross_eur"] is None
    analyst = client.get(
        f"/api/v1/analyst/quotes/{pending['quote_number']}", headers=ANALYST
    ).json()
    assert analyst["margin_pct"] == "10.53" and analyst["decision_reasons"]


def test_logs_have_request_id_and_no_personal_data(client, capsys):
    logs.setup()  # bind the JSON log handler to the captured output of this test
    capsys.readouterr()
    guest = submit(client, body("REQ-0003"), GUEST)
    token = guest["options"][0]["guest_link"].rsplit("/", 1)[1]
    client.get(f"/api/v1/guest/requests/{token}")
    client.get("/api/v1/quotes", headers=CUSTOMER_4711)
    out = capsys.readouterr().out
    lines = [json.loads(x) for x in out.splitlines() if x.startswith("{")]
    access = [x for x in lines if x["logger"] == "quote_api.access"]
    assert len(access) >= 3 and all(x["request_id"] and x["endpoint"] for x in access)
    assert {"guest", "customer"} <= {x["role"] for x in access}
    guest_email = body("REQ-0003")["guest"]["email"]
    for secret in (guest_email, token, "@kunde.example", "Lena Brandt", "Hamburg", "20457"):
        assert secret not in out
