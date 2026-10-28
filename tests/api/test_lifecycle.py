"""Quote lifecycle over HTTP: every allowed and forbidden status change, expiry, approve,
reject, reprice, changed requests, the outbox - and the database trigger as a last line."""

from __future__ import annotations

from datetime import date

import psycopg
import pytest

from tests.api.conftest import (
    ADMIN,
    ANALYST,
    CUSTOMER_2250,
    CUSTOMER_4711,
    GUEST,
    body,
    set_today,
    submit,
)

pytestmark = [pytest.mark.api, pytest.mark.db]
ACTIONS = ("accept", "decline", "approve", "reject", "reprice")


def guest_quote_no(client, token: str) -> str:
    return client.get(f"/api/v1/guest/requests/{token}").json()["options"][0]["quote_number"]


DOWNLOADS = ["DOWNLOAD_PDF", "DOWNLOAD_XLSX"]  # once the price was shown (decision 120)
ALL_ACTIONS = ["ACCEPT", "DECLINE", *DOWNLOADS]


def act(client, quote: str, action: str):
    if action == "accept":
        return client.post(
            f"/api/v1/quotes/{quote}/accept",
            json={"option": "STANDARD"},
            headers=CUSTOMER_4711 if _owner(client, quote) == "4711" else CUSTOMER_2250,
        )
    if action == "decline":
        return client.post(
            f"/api/v1/quotes/{quote}/decline",
            json={"reason": "PRICE", "text": "too high"},
            headers=CUSTOMER_4711 if _owner(client, quote) == "4711" else CUSTOMER_2250,
        )
    if action == "approve":
        return client.post(
            f"/api/v1/analyst/quotes/{quote}/approve", json={"note": "ok"}, headers=ANALYST
        )
    if action == "reject":
        return client.post(
            f"/api/v1/analyst/quotes/{quote}/reject",
            json={"reason": "capacity", "customer_message": "Leider nicht möglich."},
            headers=ANALYST,
        )
    return client.post(f"/api/v1/analyst/quotes/{quote}/reprice", headers=ANALYST)


def _owner(client, quote: str) -> str:
    return client.get(f"/api/v1/analyst/quotes/{quote}", headers=ANALYST).json()["customer_id"]


def status_of(client, quote: str) -> str:
    return client.get(f"/api/v1/analyst/quotes/{quote}", headers=ANALYST).json()["status"]


def make(client, state: str) -> str:
    """A quote of customer 4711 (SHOWN family) or 2250 (PENDING family) in `state`."""
    if state in ("SHOWN", "ACCEPTED", "DECLINED", "EXPIRED"):
        quote = submit(client, body(), CUSTOMER_4711)["options"][0]["quote_number"]
    else:
        quote = submit(client, body("REQ-0004"), CUSTOMER_2250)["options"][0]["quote_number"]
    steps = {
        "ACCEPTED": ["accept"],
        "DECLINED": ["decline"],
        "APPROVED": ["approve"],
        "WITHDRAWN": ["reject"],
    }.get(state, [])
    for step in steps:
        assert act(client, quote, step).status_code == 200
    if state == "EXPIRED":
        set_today(client, date(2026, 11, 11))  # valid until 2026-11-10
        assert status_of(client, quote) == "EXPIRED"
    assert status_of(client, quote) == state
    return quote


# Allowed transitions -> new status; everything else is refused with 409.
ALLOWED = {
    ("SHOWN", "accept"): "ACCEPTED",
    ("SHOWN", "decline"): "DECLINED",
    ("SHOWN", "reprice"): "SHOWN",
    ("PENDING_APPROVAL", "approve"): "APPROVED",
    ("PENDING_APPROVAL", "reject"): "WITHDRAWN",
    ("PENDING_APPROVAL", "reprice"): "PENDING_APPROVAL",
    ("APPROVED", "accept"): "ACCEPTED",
    ("APPROVED", "decline"): "DECLINED",
    ("APPROVED", "reprice"): "PENDING_APPROVAL",
}
STATES = ("SHOWN", "PENDING_APPROVAL", "APPROVED", "ACCEPTED", "DECLINED", "WITHDRAWN", "EXPIRED")


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("action", ACTIONS)
def test_transition(client, state, action):
    quote = make(client, state)
    r = act(client, quote, action)
    if (state, action) in ALLOWED:
        assert r.status_code == 200, r.text
        assert r.json()["status"] == ALLOWED[(state, action)]
        if action == "reprice":
            assert r.json()["version"] == 2
    else:
        assert r.status_code == 409, r.text
        code = r.json()["errors"][0]["code"]
        assert code == ("QUOTE_EXPIRED" if state == "EXPIRED" else "INVALID_STATE")
        assert status_of(client, quote) == state


def test_accept_withdraws_the_other_options_and_writes_outbox(client):
    options = submit(client, body("REQ-0002"), CUSTOMER_4711)["options"]
    assert [o["service_level"] for o in options] == ["STANDARD", "EXPRESS", "FIXED_DAY"]
    r = client.post(
        f"/api/v1/quotes/{options[0]['quote_number']}/accept",
        json={"option": "EXPRESS"},
        headers=CUSTOMER_4711,
    )
    assert r.status_code == 200 and r.json()["quote_number"] == options[1]["quote_number"]
    assert {w["service_level"] for w in r.json()["withdrawn"]} == {"STANDARD", "FIXED_DAY"}
    detail = client.get(
        f"/api/v1/quotes/{options[2]['quote_number']}", headers=CUSTOMER_4711
    ).json()
    assert detail["status"] == "WITHDRAWN" and detail["allowed_actions"] == [
        "DOWNLOAD_PDF",
        "DOWNLOAD_XLSX",
    ]
    conn = client.app.state.db_source
    with conn() as c:
        mails = c.execute(
            "SELECT template, recipient_type FROM ops.email_outbox WHERE quote_no = %s",
            (options[1]["quote_number"],),
        ).fetchall()
        events = c.execute(
            "SELECT event FROM quote.quote_event WHERE quote_id = %s ORDER BY event_id",
            (options[2]["quote_number"],),
        ).fetchall()
    assert ("QUOTE_ACCEPTED_SALES", "SALES") in mails
    assert [e[0] for e in events] == ["SHOWN", "WITHDRAWN"]
    unknown = client.post(
        f"/api/v1/quotes/{options[0]['quote_number']}/accept",
        json={"option": "FIXED_TIME"},
        headers=CUSTOMER_4711,
    )
    assert unknown.status_code == 422


def queued(client) -> list[str]:
    """Every quote number in the analyst queue (all pages: freight_test may hold many)."""
    numbers, offset = [], 0
    while True:
        page = client.get(f"/api/v1/analyst/queue?limit=200&offset={offset}", headers=ANALYST)
        items = page.json()["items"]
        numbers += [i["quote_number"] for i in items]
        offset += 200
        if offset >= page.json()["total"]:
            return numbers


def test_case_4_pending_approved_then_accepted(admin_client):
    client = admin_client  # admin connection: the test reads ops.review_queue (api_user may not)
    pending = submit(client, body("REQ-0004"), CUSTOMER_2250)["options"][0]
    quote = pending["quote_number"]
    assert quote in queued(client)
    set_today(client, date(2026, 11, 4))
    r = client.post(f"/api/v1/analyst/quotes/{quote}/approve", headers=ANALYST)
    assert r.status_code == 200
    # approval day + 14 days, but not after the pickup date 2026-11-10
    assert r.json()["valid_until"] == "2026-11-10"
    seen = client.get(f"/api/v1/quotes/{quote}", headers=CUSTOMER_2250).json()
    assert seen["status"] == "APPROVED" and seen["gross_eur"] == "523.21"
    assert seen["allowed_actions"] == ALL_ACTIONS
    detail = client.get(f"/api/v1/analyst/quotes/{quote}", headers=ANALYST).json()
    assert detail["approved_by"] == "dev-analyst"
    ok = client.post(
        f"/api/v1/quotes/{quote}/accept", json={"option": "STANDARD"}, headers=CUSTOMER_2250
    )
    assert ok.json()["status"] == "ACCEPTED"
    with client.app.state.db_source() as c:
        templates = [
            r[0]
            for r in c.execute(
                "SELECT template FROM ops.email_outbox WHERE quote_no = %s ORDER BY id", (quote,)
            ).fetchall()
        ]
        open_reviews = c.execute(
            "SELECT count(*) FROM ops.review_queue WHERE entity_id = %s AND resolved_at IS NULL",
            (f"{quote}/1",),
        ).fetchone()[0]
    assert templates == ["REQUEST_RECEIVED", "QUOTE_READY", "QUOTE_ACCEPTED_SALES"]
    assert open_reviews == 0


def test_reject_shows_the_customer_message(client):
    quote = make(client, "WITHDRAWN")
    seen = client.get(f"/api/v1/quotes/{quote}", headers=CUSTOMER_2250).json()
    assert seen["gross_eur"] is None
    assert [m["code"] for m in seen["messages"]] == ["QUOTE_REJECTED_INFO", "MESSAGE_FROM_PRICING"]
    assert seen["messages"][1]["message_de"] == "Leider nicht möglich."


def test_expired_quote_cannot_be_accepted_and_stays_expired(client):
    quote = submit(client, body(), CUSTOMER_4711)["options"][0]["quote_number"]
    set_today(client, date(2026, 11, 11))
    r = client.post(
        f"/api/v1/quotes/{quote}/accept", json={"option": "STANDARD"}, headers=CUSTOMER_4711
    )
    assert r.status_code == 409 and r.json()["errors"][0]["code"] == "QUOTE_EXPIRED"
    detail = client.get(f"/api/v1/quotes/{quote}", headers=CUSTOMER_4711).json()
    assert detail["status"] == "EXPIRED" and detail["allowed_actions"] == [
        "DOWNLOAD_PDF",
        "DOWNLOAD_XLSX",
    ]
    events = [
        e["event"]
        for e in client.get(f"/api/v1/analyst/quotes/{quote}", headers=ANALYST).json()["events"]
    ]
    assert events == ["SHOWN", "EXPIRED"]


def test_changed_request_gets_version_2(client):
    first = submit(client, body(), CUSTOMER_4711)["options"][0]
    changed = body(replaces_quote_no=first["quote_number"])
    changed["lines"][0].update(quantity=5, total_weight_kg=1800)
    second = submit(client, changed, CUSTOMER_4711)["options"][0]
    assert (second["quote_number"], second["version"]) == (first["quote_number"], 2)
    versions = client.get(f"/api/v1/analyst/quotes/{first['quote_number']}", headers=ANALYST).json()
    assert [(v["version"], v["status"]) for v in versions["versions"]] == [
        (1, "WITHDRAWN"),
        (2, "SHOWN"),
    ]
    foreign = body("REQ-0004", replaces_quote_no=first["quote_number"])
    r = client.post("/api/v1/quotes", json=foreign, headers=CUSTOMER_2250)
    assert r.status_code == 422 and r.json()["errors"][0]["code"] == "REPLACED_QUOTE_UNKNOWN"


def test_reprice_after_a_reference_data_change(admin_client):
    client = admin_client  # admin connection: may change reference data (rolled back)
    quote = submit(client, body(), CUSTOMER_4711)["options"][0]
    assert quote["gross_eur"] == "592.76"
    with client.app.state.db_source() as c:
        c.execute("UPDATE ref.surcharge_rule SET value = value + 10 WHERE charge_code = 'AVIS'")
        c.execute("UPDATE ref.build_info SET build_id = 'test-reference-change'")
    r = client.post(f"/api/v1/analyst/quotes/{quote['quote_number']}/reprice", headers=ANALYST)
    assert r.status_code == 200 and r.json()["version"] == 2
    seen = client.get(f"/api/v1/quotes/{quote['quote_number']}", headers=CUSTOMER_4711).json()
    assert seen["version"] == 2 and seen["gross_eur"] == "604.66"  # + 10.00 net + 19 % VAT
    status = client.get("/api/v1/admin/status", headers=ADMIN).json()
    assert status["cache"]["build_id"] == "test-reference-change"


def test_guest_accepts_through_the_link(client):
    link = submit(client, body("REQ-0003"), GUEST)["options"][0]["guest_link"]
    token = link.rsplit("/", 1)[1]
    quote = guest_quote_no(client, token)
    r = client.post(
        f"/api/v1/guest/requests/{token}/quotes/{quote}/accept", json={"option": "STANDARD"}
    )
    assert r.status_code == 200 and r.json()["status"] == "ACCEPTED"
    again = client.post(
        f"/api/v1/guest/requests/{token}/quotes/{quote}/decline", json={"reason": "OTHER"}
    )
    assert again.status_code == 409


def test_database_refuses_forbidden_status_change(client):
    quote = make(client, "DECLINED")
    with client.app.state.db_source() as c, pytest.raises(psycopg.errors.CheckViolation):
        with c.transaction():
            c.execute(
                "UPDATE quote.quote SET status = 'ACCEPTED', accepted_at = now() "
                "WHERE quote_id = %s",
                (quote,),
            )


# --- replays show the current state (phase 9 review) ---------------------------------------


def replay(client, data: dict, headers: dict) -> dict:
    r = client.post("/api/v1/quotes", json=data, headers=headers)
    assert r.status_code == 200 and r.headers["Idempotent-Replay"] == "true", r.text
    return r.json()


def test_replay_after_expiry_shows_expired(client):
    data = body()
    first = submit(client, data, CUSTOMER_4711)["options"][0]
    assert first["status"] == "SHOWN" and first["allowed_actions"] == [
        "ACCEPT",
        "DECLINE",
        *DOWNLOADS,
    ]
    set_today(client, date(2026, 11, 11))  # valid until 2026-11-10
    again = replay(client, data, CUSTOMER_4711)["options"][0]
    assert (again["status"], again["allowed_actions"]) == (
        "EXPIRED",
        DOWNLOADS,
    )
    assert again["gross_eur"] == first["gross_eur"] and again["valid_until"] == "2026-11-10"
    assert status_of(client, first["quote_number"]) == "EXPIRED"  # stored, with its event


def test_replay_after_acceptance_shows_accepted_and_withdrawn(client):
    data = body("REQ-0002")
    options = submit(client, data, CUSTOMER_4711)["options"]
    accepted = client.post(
        f"/api/v1/quotes/{options[0]['quote_number']}/accept",
        json={"option": "EXPRESS"},
        headers=CUSTOMER_4711,
    )
    assert accepted.status_code == 200
    again = {o["service_level"]: o for o in replay(client, data, CUSTOMER_4711)["options"]}
    assert again["EXPRESS"]["status"] == "ACCEPTED"
    assert again["STANDARD"]["status"] == again["FIXED_DAY"]["status"] == "WITHDRAWN"
    assert all("ACCEPT" not in o["allowed_actions"] for o in again.values())


def test_replay_after_approval_shows_the_price(client):
    data = body("REQ-0004")
    first = submit(client, data, CUSTOMER_2250)["options"][0]
    assert first["gross_eur"] is None and first["allowed_actions"] == []
    client.post(f"/api/v1/analyst/quotes/{first['quote_number']}/approve", headers=ANALYST)
    again = replay(client, data, CUSTOMER_2250)["options"][0]
    assert (again["status"], again["gross_eur"]) == ("APPROVED", "523.21")
    assert again["allowed_actions"] == ALL_ACTIONS and again["lines"]


def test_older_schema_versions_are_accepted_answers_are_current(client):
    data = body(schema_version="1.0")
    answer = client.post("/api/v1/quotes", json=data, headers=CUSTOMER_4711)
    assert answer.status_code == 201 and answer.json()["schema_version"] == "1.5"
    newer = client.post("/api/v1/quotes", json=body(schema_version="1.1"), headers=CUSTOMER_4711)
    assert newer.status_code == 201
    unknown = client.post("/api/v1/quotes", json=body(schema_version="2.0"), headers=CUSTOMER_4711)
    assert unknown.status_code == 422
    assert unknown.json()["errors"][0]["code"] == "SCHEMA_VERSION_UNSUPPORTED"
