"""Contract 1.6: measures preview for the request form and the analyst summary."""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.api.conftest import ANALYST, CUSTOMER_4711, body, submit

pytestmark = [pytest.mark.api, pytest.mark.db]

PREVIEW = "/api/v1/preview/measures"


def pallets(quantity: int, kg: int, stackable: bool = False) -> dict:
    return {
        "quantity": quantity,
        "packaging": "EUP",
        "height_cm": "150",
        "total_weight_kg": str(kg),
        "stackable": stackable,
    }


def test_preview_returns_measures_and_never_a_price(client):
    r = client.post(PREVIEW, json={"lines": [pallets(2, 400)]})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["schema_version"] == "1.7"
    line = data["lines"][0]
    assert (Decimal(line["length_cm"]), Decimal(line["width_cm"])) == (120, 80)  # packaging
    assert Decimal(line["ldm"]) == Decimal(data["chargeable_weight"]["ldm"])
    assert data["service_type"] == "GROUPAGE"
    assert Decimal(data["truck_ldm"]) > Decimal(line["ldm"])
    assert "Chargeable weight" in data["chargeable_weight"]["explanation"]["message_en"]
    assert data["route"] is None
    text = r.text.lower()
    assert "eur" not in text.replace("message", "") and "price" not in text


def test_preview_route_uses_the_engine_distance(client):
    data = client.post(
        PREVIEW, json={"lines": [pallets(1, 300)], "pickup_plz": "20457", "delivery_plz": "80331"}
    ).json()
    route = data["route"]
    assert route["pickup"]["city"] and route["delivery"]["plz"] == "80331"
    assert route["road_km"] == 764  # the phase 4 example Hamburg -> Munich
    assert Decimal(route["pickup"]["lat"]) > Decimal(route["delivery"]["lat"])  # north to south


def test_preview_answers_the_route_without_goods(client):
    data = client.post(PREVIEW, json={"lines": [], "pickup_plz": "20457", "delivery_plz": "80331"})
    assert data.status_code == 200, data.text
    assert data.json()["route"]["road_km"] == 764
    assert data.json()["chargeable_weight"] is None and data.json()["lines"] == []


def test_preview_stays_quiet_about_an_unknown_postcode(client):
    data = client.post(
        PREVIEW, json={"lines": [pallets(1, 300)], "pickup_plz": "00001", "delivery_plz": "80331"}
    ).json()
    assert data["route"] is None


def test_preview_checks_the_goods_like_a_request(client):
    line = pallets(1, 300)
    del line["total_weight_kg"]
    r = client.post(PREVIEW, json={"lines": [line]})
    assert r.status_code == 422
    assert r.json()["errors"][0]["field"] == "lines[0].weight_per_unit_kg"
    assert client.post(PREVIEW, json={"lines": [pallets(1, 300)], "price": 1}).status_code == 422


def test_preview_chooses_the_shipment_type_from_the_rules(client):
    big = client.post(PREVIEW, json={"lines": [pallets(30, 18000)]}).json()
    assert big["service_type"] == "FTL"
    dedicated = client.post(PREVIEW, json={"lines": [pallets(1, 300)], "dedicated_truck": True})
    assert dedicated.json()["service_type"] == "FTL"
    limits = client.get("/api/v1/reference/form-options").json()["service_types"]
    assert [x["service_type"] for x in limits][0] == "GROUPAGE"
    assert [x["priority"] for x in limits] == sorted(x["priority"] for x in limits)


def test_analyst_summary(client):
    assert client.get("/api/v1/analyst/summary").status_code == 401
    assert client.get("/api/v1/analyst/summary", headers=CUSTOMER_4711).status_code == 403
    submit(client, body(), CUSTOMER_4711)
    data = client.get("/api/v1/analyst/summary", headers=ANALYST).json()
    queue = client.get("/api/v1/analyst/queue", headers=ANALYST).json()
    assert data["waiting"] == queue["total"]
    assert data["approved_today"] >= 0 and data["review_target_hours"]
    if data["waiting"]:
        assert data["oldest_waiting_working_hours"] is not None
        assert data["average_margin_pct_waiting"] is not None


def test_form_options_carry_validity_and_review_target(client):
    data = client.get("/api/v1/reference/form-options").json()
    assert data["quote_validity_days"] > 0
    assert Decimal(data["review_target_hours"]) > 0
    levels = {x["code"]: x["transit_days"] for x in data["service_levels"]}
    assert levels["EXPRESS"] < levels["STANDARD"]


def test_analyst_detail_names_the_minimum_margin(client):
    answer = submit(client, body(), CUSTOMER_4711)
    number = answer["options"][0]["quote_number"]
    data = client.get(f"/api/v1/analyst/quotes/{number}", headers=ANALYST).json()
    assert Decimal(data["min_margin_pct"]) > 0
