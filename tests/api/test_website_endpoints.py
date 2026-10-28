"""API additions for the website (phase 10, contract 1.2)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from quote_api.services.worktime import working_hours
from tests.api.conftest import ANALYST, CUSTOMER_2250, CUSTOMER_4711, GUEST, body, submit

pytestmark = [pytest.mark.api, pytest.mark.db]


def test_company_profile_is_public_and_has_no_bank_details(client):
    r = client.get("/api/v1/reference/company")
    assert r.status_code == 200
    data = r.json()
    assert data["name"] and data["schema_version"] == "1.5"
    assert not {"iban", "bic", "bank_name", "logo_path"} & set(data)


@pytest.mark.parametrize("lang", ["de", "en"])
def test_terms_in_both_languages(client, lang):
    data = client.get(f"/api/v1/reference/terms?lang={lang}").json()
    assert data["language"] == lang and len(data["terms"]) >= 5
    assert [t["no"] for t in data["terms"]] == sorted(t["no"] for t in data["terms"])
    assert client.get("/api/v1/reference/terms?lang=fr").status_code == 422


def test_pickup_dates_follow_the_state_holidays(client):
    hamburg = client.get("/api/v1/reference/pickup-dates?plz=20457").json()
    assert hamburg["today"] == "2026-11-02" and hamburg["earliest"] == "2026-11-03"
    assert hamburg["latest"] == "2027-01-31" and hamburg["state"] == "Hamburg"
    days = set(hamburg["dates"])
    assert "2026-11-08" not in days  # Sunday
    assert "2026-12-25" not in days  # Christmas
    assert "2026-11-10" in days
    # 1 November is a holiday in Bavaria, not in Hamburg; Reformation Day only in the north
    munich = set(client.get("/api/v1/reference/pickup-dates?plz=80331").json()["dates"])
    assert "2026-11-18" not in days or "2026-11-18" in munich
    assert client.get("/api/v1/reference/pickup-dates?plz=00001").status_code == 404
    national = client.get("/api/v1/reference/pickup-dates").json()
    assert national["state"] is None and national["dates"]


def test_me(client):
    assert client.get("/api/v1/me").status_code == 401
    me = client.get("/api/v1/me", headers=CUSTOMER_4711).json()
    assert (me["user_id"], me["role"], me["customer_id"]) == (
        "dev-customer-4711",
        "CUSTOMER",
        "4711",
    )
    assert me["customer_name"]
    analyst = client.get("/api/v1/me", headers=ANALYST).json()
    assert analyst["role"] == "ANALYST" and analyst["customer_id"] is None


def test_quote_detail_has_goods_weight_explanation_and_warnings(client):
    quote = submit(client, body(), CUSTOMER_4711)["options"][0]["quote_number"]
    detail = client.get(f"/api/v1/quotes/{quote}", headers=CUSTOMER_4711).json()
    assert detail["goods"][0]["quantity"] == 4 and detail["goods"][0]["packaging"] == "EUP"
    weight = detail["chargeable_weight"]
    assert (weight["chargeable_kg"], weight["basis"]) == ("2400", "LDM")
    assert "2.400 kg" in weight["explanation"]["message_de"]
    assert "2,400 kg" in weight["explanation"]["message_en"]
    assert [w["code"] for w in detail["warnings"]] == ["WAITING_TIME_NOT_QUOTED"]


def test_defaults_applied_are_shown_on_the_quote(client):
    data = body()
    for name in ("length_cm", "width_cm", "height_cm", "stackable"):
        data["lines"][0].pop(name)
    quote = submit(client, data, CUSTOMER_4711)["options"][0]["quote_number"]
    detail = client.get(f"/api/v1/quotes/{quote}", headers=CUSTOMER_4711).json()
    assert {d["field"] for d in detail["defaults_applied"]} >= {"lines[0].height_cm"}


def test_original_request_for_change_request(client):
    data = body()
    quote = submit(client, data, CUSTOMER_4711)["options"][0]["quote_number"]
    original = client.get(f"/api/v1/quotes/{quote}/request", headers=CUSTOMER_4711)
    assert original.status_code == 200
    got = original.json()
    assert got["request_id"] == data["request_id"] and got["terms_accepted"] is False
    assert got["pickup"]["plz"] == "20457" and got["pickup"]["date"] == "2026-11-10"
    assert got["lines"][0]["quantity"] == 4 and got["extras"]["avis"] is True
    # sent back with a new id and replaces_quote_no it gives version 2
    changed = {**got, "request_id": body()["request_id"], "replaces_quote_no": quote,
               "terms_accepted": True}  # fmt: skip
    v2 = submit(client, changed, CUSTOMER_4711)["options"][0]
    assert (v2["quote_number"], v2["version"]) == (quote, 2)
    other = client.get(f"/api/v1/quotes/{quote}/request", headers=CUSTOMER_2250)
    assert other.status_code == 404


def test_queue_has_waiting_hours_and_target(client):
    submit(client, body("REQ-0004"), CUSTOMER_2250)
    queue = client.get("/api/v1/analyst/queue?limit=1", headers=ANALYST).json()
    assert queue["review_target_hours"] == "4.0"
    item = queue["items"][0]
    assert item["created_at"] and item["waiting_working_hours"] is not None


def test_working_hours():
    office = (time(8), time(17))
    berlin = "Europe/Berlin"
    # Friday 16:00 -> Monday 10:00 (Berlin, UTC+1 in November): 1 h + 2 h
    start = datetime(2026, 11, 6, 15, 0, tzinfo=UTC)
    end = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)
    assert str(working_hours(start, end, *office, berlin)) == "3.0"
    # over Christmas: 24 and 25 December are no working days (24th is a weekday, not a
    # national holiday -> counted)
    start = datetime(2026, 12, 23, 16, 0, tzinfo=UTC)  # 17:00 Berlin
    end = datetime(2026, 12, 28, 8, 0, tzinfo=UTC)  # Monday 09:00
    assert str(working_hours(start, end, *office, berlin)) == "10.0"
    assert str(working_hours(end, start, *office, berlin)) == "0.0"


def test_guest_quote_detail_has_the_same_extras(client):
    link = submit(client, body("REQ-0003"), GUEST)["options"][0]["guest_link"]
    detail = client.get(f"/api/v1/guest/requests/{link.rsplit('/', 1)[1]}").json()["options"][0]
    assert detail["chargeable_weight"]["chargeable_kg"] == "2400" and detail["goods"]
    assert date.fromisoformat(detail["valid_until"]) >= date(2026, 11, 2)


def test_postcode_lists_every_located_place(client):
    info = client.get("/api/v1/postcodes/01109").json()
    assert info["city"] in info["places"] and len(info["places"]) > 1
    hamburg = client.get("/api/v1/postcodes/20457").json()["places"]
    assert hamburg[0] == "Hamburg" and hamburg[1:] == sorted(hamburg[1:])
