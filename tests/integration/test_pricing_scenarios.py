"""Pricing engine against the real reference data (marker db), as api_user.

Golden test: the worked example must reproduce data/ground_truth/example_expected.csv
line by line. Scenario tests cover the rules of docs/pricing_rules.md with real price
lists, contracts, postcodes and history. Store tests save quotes inside a transaction that
is rolled back. Issue date ("today") is fixed to 2026-10-27.
"""

import csv
import statistics
import time
from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from pricing_engine import engine, store
from pricing_engine.models import QuoteRequest, parse_request
from pricing_engine.reference import MarginPolicy, load_geography

pytestmark = pytest.mark.db

TODAY = date(2026, 10, 27)
CACHE = engine.SnapshotCache()
ROOT = Path(__file__).resolve().parents[2]
GROUND_TRUTH = ROOT / "data" / "ground_truth" / "example_expected.csv"


def body(**changes) -> dict:
    data = {
        "request_id": "S-1",
        "customer_no": "4711",
        "pickup": {"plz": "20457"},
        "delivery": {"plz": "80331"},
        "pickup_date": "2026-11-10",
        "lines": [
            {
                "quantity": 4,
                "packaging_code": "EUP",
                "length_cm": 120,
                "width_cm": 80,
                "height_cm": 150,
                "total_weight_kg": 1450,
            }
        ],
        "accessorials": {"avis": True, "tail_lift_delivery": True, "pallet_exchange": True},
        "goods_value_eur": 18000,
        "insurance": True,
    }
    data.update(changes)
    return data


def guest(**changes) -> dict:
    return body(customer_no=None, guest={"email": "buyer@example.org"}, **changes)


def pallets(n: int, kg: int, stackable: bool = False, height: int = 150) -> list[dict]:
    return [
        {
            "quantity": n,
            "packaging_code": "EUP",
            "length_cm": 120,
            "width_cm": 80,
            "height_cm": height,
            "total_weight_kg": kg,
            "stackable": stackable,
        }
    ]


def request_of(data: dict) -> QuoteRequest:
    request, errors = parse_request(data)
    assert not errors, errors
    return request


@pytest.fixture
def api(user_db):
    return user_db("api_user")


@pytest.fixture
def run(api):
    def price(data: dict, adjust=None):
        request = request_of(data)
        snap = engine.prepare(api, request, TODAY, CACHE)
        if adjust is not None:
            snap = adjust(snap)
        return engine.price(request, snap)

    return price


def std(result):
    assert result.status == "PRICED", (result.errors, result.unpriced)
    return result.options[0]


def lines(option) -> dict[str, D]:
    return {x.charge_code: x.amount for x in option.lines}


def reasons(option) -> set[str]:
    return {r.code for r in option.decision.reasons}


# --- golden test ---------------------------------------------------------------------------


def test_worked_example_matches_ground_truth(run):
    gt = {r["item"]: r["value"] for r in csv.DictReader(GROUND_TRUTH.open(encoding="utf-8"))}
    result = run(body())
    o = std(result)
    m = result.measures
    by = lines(o)
    cost = {c.code: c.amount for c in o.cost.lines}
    actual = {
        "customer_no": o.customer_no,
        "road_km": str(o.road_km),
        "zone": str(o.zone),
        "zone_method": result.trace["steps"][2]["zone_method"],
        "volume_m3": str(m.volume_m3),
        "ldm": str(m.ldm),
        "chargeable_kg": str(m.chargeable_kg),
        "service_type": o.service_type,
        "contract_id": o.contract_id,
        "base_freight": str(by["BASE_FREIGHT"]),
        "discount": str(by["DISCOUNT"]),
        "net_base_freight": str(o.net_base),
        "diesel": str(by["DIESEL"]),
        "toll": str(by["TOLL"]),
        "extra_avis": str(by["AVIS"]),
        "extra_tail_lift_delivery": str(by["TAIL_LIFT_DELIVERY"]),
        "extra_pallet_exchange": str(by["PALLET_EXCHANGE"]),
        "insurance": str(by["INSURANCE"]),
        "net_total": str(o.net_total),
        "vat": str(o.vat),
        "gross_total": str(o.gross_total),
        "subcontractor": o.cost.sub_id,
        "cost_freight": str(cost["FREIGHT"]),
        "cost_diesel": str(cost["DIESEL"]),
        "cost_toll": str(cost["TOLL"]),
        "cost_avis": str(cost["AVIS"]),
        "cost_tail_lift": str(cost["TAIL_LIFT_DELIVERY"]),
        "cost_pallet_exchange": str(cost["PALLET_EXCHANGE"]),
        "cost_insurance": str(cost["INSURANCE"]),
        "cost_total": str(o.cost.total),
        "margin_pct": f"{o.margin_pct:.1f}",
        "net_base_per_100kg": f"{o.base_per_100kg:.2f}",
        "history_band": o.history.band_code,
        "history_n": str(o.history.n),
        "history_p10": str(o.history.p10),
        "history_median": str(o.history.median),
        "history_p90": str(o.history.p90),
        "history_verdict": o.history.verdict,
    }
    for item, value in actual.items():
        expected = gt[item]
        try:
            same = D(value) == D(expected)
        except ArithmeticError:
            same = value == expected
        assert same, f"{item}: engine {value}, ground truth {expected}"
    assert gt["tariff_id"] == "STD-2026" and o.tariff_id == "STD-20260101"
    assert gt["diesel_pct"] == "11.50" and o.lines[2].rate == D("11.50")
    assert o.decision.status == "SHOWN"


# --- scenarios -----------------------------------------------------------------------------


def test_guest_same_shipment_gets_standard_list_without_discount(run):
    o = std(run(guest()))
    assert o.contract_id is None and "DISCOUNT" not in lines(o)
    assert (o.net_total, o.gross_total) == (D("534.83"), D("636.45"))
    assert (o.history.scope, o.history.compared, o.history.verdict) == (
        "ALL",
        "STANDARD_EQUIVALENT",
        "WITHIN",
    )


def test_stackable_pallets(run):
    result = run(body(lines=pallets(4, 1450, stackable=True)))
    assert (result.measures.ldm, result.measures.chargeable_kg) == (D("0.80"), 1500)
    assert std(result).lines[0].source_tariff_line_id == "STD-20260101/7/1000"


def test_parcel_of_80_kg_priced_per_shipment(run):
    # one carton: 0.05 ldm = 75 kg, actual 80 kg -> 80 kg chargeable, per-shipment bracket
    cartons = [
        {
            "quantity": 1,
            "packaging_code": "CARTON",
            "length_cm": 40,
            "width_cm": 30,
            "height_cm": 30,
            "total_weight_kg": 80,
        }
    ]
    o = std(run(body(lines=cartons, accessorials={}, insurance=False)))
    assert (o.lines[0].basis, o.lines[0].source_tariff_line_id) == ("FLAT", "STD-20260101/7/50")
    assert o.history.verdict == "NO_HISTORY"


def test_minimum_charge_top_up_after_discount(run):
    # 0.02 ldm = 30 kg chargeable: bracket up to 30 kg = 45.00 = the minimum charge
    parcel = [
        {
            "quantity": 1,
            "packaging_code": "CARTON",
            "length_cm": 20,
            "width_cm": 20,
            "height_cm": 20,
            "total_weight_kg": 20,
        }
    ]
    o = std(run(body(delivery={"plz": "21073"}, lines=parcel, accessorials={}, insurance=False)))
    assert o.zone == 1
    by = lines(o)
    assert by["BASE_FREIGHT"] == D("45.00") and by["DISCOUNT"] == D("-3.60")
    assert by["MIN_CHARGE"] == D("3.60") and o.net_base == D("45.00")


def test_part_load(run):
    result = run(body(lines=pallets(10, 6000), accessorials={}, insurance=False))
    o = std(result)
    assert (o.service_type, result.measures.ldm) == ("PART_LOAD", D("4.00"))
    assert o.lines[0].amount == D("500.00")  # 4.00 ldm x 125.00 (over 750 km)


def test_ftl_guest_toll_from_toll_table(run):
    o = std(run(guest(lines=pallets(33, 20000), accessorials={}, insurance=False)))
    assert (o.service_type, o.vehicle) == ("FTL", "40t")
    toll = next(x for x in o.lines if x.charge_code == "TOLL")
    assert toll.rate == D("0.9") * D("34.80") / 100
    assert toll.amount == D("239.28")  # 0.3132 x 764
    assert o.lines[0].amount == D("1146.00")  # 764 km x 1.50


def test_adr_surcharge(run):
    adr = pallets(4, 1450)
    adr[0]["un_numbers"] = ["1993"]
    o = std(run(body(lines=adr)))
    assert lines(o)["ADR"] == D("72.00")
    assert {c.code: c.amount for c in o.cost.lines}["ADR"] == D("52.80")


def test_sylt_island(run):
    o = std(run(body(delivery={"plz": "25980"})))
    assert lines(o)["ISLAND"] == D("45.00") and o.zone == 1


def test_express_and_fixed_day(run):
    result = run(body(service_levels=["EXPRESS", "FIXED_DAY"]))
    by_level = {o.service_level: o for o in result.options}
    assert lines(by_level["EXPRESS"])["EXPRESS"] == D("122.10")
    assert by_level["EXPRESS"].gross_total == D("738.06")
    assert by_level["FIXED_DAY"].gross_total == D("616.56")


def test_insurance_below_minimum(run):
    assert lines(std(run(body(goods_value_eur=5000))))["INSURANCE"] == D("10.00")


def test_both_ends_in_depot_area_zone_1(run):
    o = std(run(body(delivery={"plz": "22113"})))
    assert o.zone == 1
    assert (
        run(body(delivery={"plz": "22113"})).trace["steps"][2]["zone_method"] == "BOTH_IN_CATCHMENT"
    )


def test_cologne_to_munich_distance_band(run):
    result = run(body(pickup={"plz": "50667"}))
    step = result.trace["steps"][2]
    assert step["zone_method"] == "DISTANCE_BAND"
    assert std(result).zone == 6 and 500 < step["road_km"] <= 650


def _plz3_partner(api, near: bool) -> str:
    rows = api.execute(
        "SELECT plz FROM ref.postal_code WHERE location_accuracy = 'PLZ3_CENTROID' "
        "AND NOT review_required ORDER BY plz LIMIT 400"
    ).fetchall()
    for (plz,) in rows:
        km = load_geography(api, "20457", plz, date(2026, 11, 10)).road_km
        close = (
            any(abs(km - edge) <= 15 for edge in range(100, 900, 100) if edge != 300)
            or abs(km - 650) <= 15
        )
        if close == near:
            return plz
    pytest.skip("no PLZ3 centroid postcode found for this case")


def test_plz3_centroid_near_and_far_from_zone_edge(api, run):
    near = std(run(body(delivery={"plz": _plz3_partner(api, True)})))
    assert "POSTCODE_PLZ3_NEAR_ZONE_EDGE" in reasons(near)
    far = run(body(delivery={"plz": _plz3_partner(api, False)}))
    assert all("POSTCODE_PLZ3" not in r for o in far.options for r in reasons(o))


def test_jungholz_always_reviewed(run):
    o = std(run(body(delivery={"plz": "87491"})))
    assert o.decision.status == "PENDING_APPROVAL" and "POSTCODE_REVIEW_REQUIRED" in reasons(o)


def test_own_price_list_with_toll_included(run):
    o = std(run(body(customer_no="2250")))
    assert o.tariff_id == "KT-2250-20260101" and o.contract_id == "RV-2026-2250"
    assert "TOLL" not in lines(o) and "DISCOUNT" not in lines(o)


def test_group_price_list(run):
    o = std(run(body(customer_no="4890")))
    assert o.tariff_id == "GRP-RETAIL_PARTNERS-20250101"
    discount = next(x for x in o.lines if x.charge_code == "DISCOUNT")
    assert discount.rate == D("2.50")


def test_fixed_diesel_and_toll_per_km(run):
    o = std(run(body(customer_no="2622")))
    diesel = next(x for x in o.lines if x.charge_code == "DIESEL")
    toll = next(x for x in o.lines if x.charge_code == "TOLL")
    assert diesel.rate == D("8.00") and (toll.basis, toll.amount) == ("PER_KM", D("35.91"))


def test_on_request_cell(api, run):
    plz2 = api.execute(
        "SELECT min(plz2_from) FROM ref.tariff_zone_map WHERE tariff_id = 'STANDARD' AND zone = 8"
    ).fetchone()[0]
    plz = api.execute(
        "SELECT min(plz) FROM ref.postal_code WHERE plz2 = %s AND location_accuracy = 'EXACT'",
        (plz2,),
    ).fetchone()[0]
    result = run(body(customer_no="6373", delivery={"plz": plz}, lines=pallets(4, 2600)))
    codes = {r.code for r in result.unpriced} | {c for o in result.options for c in reasons(o)}
    assert "ON_REQUEST_PRICE" in codes


def test_no_price_list_in_2028_uses_history_fallback(run):
    # 2027 lists exist since phase 8; nothing is valid in 2028 yet
    result = run(body(pickup_date="2028-01-11"))
    o = std(result)
    assert o.price_source == "HISTORY_FALLBACK" and o.tariff_id is None
    assert o.lines[0].amount == D("380.88")  # list median 15.87 x 24, no contract in 2028
    assert "HISTORY_FALLBACK" in reasons(o) and o.decision.status == "PENDING_APPROVAL"
    assert "DIESEL_PROVISIONAL" in [w.code for w in result.warnings]


def test_no_price_list_and_no_history(run):
    result = run(body(pickup_date="2028-01-11", delivery={"plz": "01067"}))
    assert result.status == "NEEDS_APPROVAL"
    assert result.unpriced[-1].code == "NO_TARIFF_NO_HISTORY"


def test_over_truck_capacity(run):
    result = run(body(lines=pallets(40, 30000)))
    assert (result.status, result.unpriced[0].code) == ("NEEDS_APPROVAL", "OVER_TRUCK_CAPACITY")


def test_margin_below_floor(run):
    def strict(snap):
        return replace(
            snap,
            margin_policies=tuple(
                MarginPolicy(
                    m.service_type, D(25), m.max_auto_quote_eur, m.approval_role, m.valid_from
                )
                for m in snap.margin_policies
            ),
        )

    o = std(run(body(), strict))
    assert reasons(o) == {"MARGIN_BELOW_FLOOR"}


def test_gross_above_auto_limit(run):
    o = std(run(body(goods_value_eur=5_000_000)))
    assert "GROSS_ABOVE_AUTO_LIMIT" in reasons(o)


def test_wrong_zone_price_is_below_history(run):
    def cheap(snap):
        zone3 = {(x.tariff_id, x.kg_from): x.price for x in snap.tariff_lines if x.zone == 3}
        return replace(
            snap,
            tariff_lines=tuple(
                replace(x, price=zone3[(x.tariff_id, x.kg_from)]) if x.zone == 7 else x
                for x in snap.tariff_lines
            ),
        )

    o = std(run(body(), cheap))
    assert o.history.verdict == "BELOW" and "HISTORY_BELOW" in reasons(o)


def test_diesel_provisional_still_shown(run):
    result = run(body(pickup_date="2026-12-08"))
    assert "DIESEL_PROVISIONAL" in [w.code for w in result.warnings]
    assert std(result).decision.status == "SHOWN"


def test_out_of_scope(run):
    assert run(body(temperature_controlled=True)).unpriced[0].code == "OUT_OF_SCOPE"
    assert run(body(customer_no="5382")).unpriced[0].code == "OUT_OF_SCOPE"
    foreign = run(body(delivery={"plz": "6691", "country": "AT"}))
    assert foreign.unpriced[0].code == "OUT_OF_SCOPE"


def test_every_vehicle_has_one_toll_rate(api):
    rows = api.execute(
        "SELECT v.vehicle, count(t.*) FROM ref.vehicle_toll_class AS v LEFT JOIN ref.toll_rate "
        "AS t ON (t.weight_class, t.axles, t.emission_class) = "
        "(v.toll_weight_class, v.toll_axles, v.toll_emission_class) AND t.co2_class = 1 "
        "AND t.valid_from <= '2026-11-10' AND '2026-11-10' < t.valid_to GROUP BY v.vehicle"
    ).fetchall()
    assert dict(rows) == {"7.5t": 1, "12t": 1, "40t": 1}


# --- store ---------------------------------------------------------------------------------


def _save(api, data: dict):
    request = request_of(data)
    snap = engine.prepare(api, request, TODAY, CACHE)
    return store.save(api, request, engine.price(request, snap), snap, data)


def _count(api, table: str) -> int:
    return api.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_save_example_and_same_request_twice(api):
    first = _save(api, body(request_id="STORE-1", service_levels=["EXPRESS"]))
    assert first.created and first.request_status == "PRICED"
    assert [q.service_level for q in first.quotes] == ["STANDARD", "EXPRESS"]
    row = api.execute(
        "SELECT status, issue_date, valid_until, net_amount_eur, discount_eur, vat_eur, "
        "gross_amount_eur, hist_check, engine_version FROM quote.quote WHERE quote_id = %s",
        (first.quotes[0].quote_id,),
    ).fetchone()
    assert row == (
        "SHOWN",
        TODAY,
        date(2026, 11, 10),
        D("498.12"),
        D("30.34"),
        D("94.64"),
        D("592.76"),
        "WITHIN",
        engine.ENGINE_VERSION,
    )
    assert (
        api.execute(
            "SELECT count(*) FROM quote.quote_line WHERE quote_id = %s", (first.quotes[0].quote_id,)
        ).fetchone()[0]
        == 8
    )
    counts = [
        _count(api, t)
        for t in ("quote.rfq", "quote.quote", "quote.quote_line", "quote.quote_event")
    ]
    again = _save(api, body(request_id="STORE-1", service_levels=["EXPRESS"]))
    assert not again.created and again.quotes == first.quotes
    assert counts == [
        _count(api, t)
        for t in ("quote.rfq", "quote.quote", "quote.quote_line", "quote.quote_event")
    ]
    with pytest.raises(store.StoreError, match="REQUEST_ID_REUSED"):
        _save(api, body(request_id="STORE-1"))


def test_changed_request_gets_version_2(api):
    first = _save(api, body(request_id="STORE-A"))
    second = _save(
        api, body(request_id="STORE-B", previous_request_id="STORE-A", lines=pallets(4, 1900))
    )
    assert second.quotes[0].quote_id == first.quotes[0].quote_id
    assert second.quotes[0].version == 2
    rows = api.execute(
        "SELECT version, status FROM quote.quote WHERE quote_id = %s ORDER BY version",
        (first.quotes[0].quote_id,),
    ).fetchall()
    assert rows == [(1, "WITHDRAWN"), (2, "SHOWN")]


def test_guest_quote_has_public_token_and_pending_quote_gets_review_item(api):
    saved = _save(api, guest(request_id="STORE-G"))
    assert len(saved.quotes[0].public_token) >= 32
    pending = _save(api, body(request_id="STORE-P", delivery={"plz": "87491"}))
    assert pending.quotes[0].status == "PENDING_APPROVAL" and pending.review_items == 1
    unpriced = _save(api, body(request_id="STORE-U", temperature_controlled=True))
    assert unpriced.request_status == "NEEDS_APPROVAL" and unpriced.review_items == 1
    assert (
        api.execute("SELECT status FROM quote.rfq WHERE request_id = 'STORE-U'").fetchone()[0]
        == "NEEDS_APPROVAL"
    )


def test_rejected_request_is_stored_without_quotes(api):
    saturday = body(request_id="STORE-REJ", pickup_date="2026-11-14")
    saved = _save(api, saturday)
    assert (saved.created, saved.request_status, saved.quotes) == (True, "REJECTED_INPUT", [])
    status, errors, plz = api.execute(
        "SELECT status, input_errors, pickup_plz FROM quote.rfq WHERE rfq_id = %s",
        (saved.rfq_id,),
    ).fetchone()
    assert (status, [e["code"] for e in errors], plz) == (
        "REJECTED_INPUT",
        ["PICKUP_NOT_WORKING_DAY"],
        "20457",
    )
    for table in ("quote.quote", "quote.rfq_line"):
        n = api.execute(f"SELECT count(*) FROM {table} WHERE rfq_id = %s", (saved.rfq_id,))
        assert n.fetchone()[0] == 0
    again = _save(api, saturday)
    assert not again.created and again.rfq_id == saved.rfq_id


def test_unreadable_request_keeps_raw_body_and_error_codes(admin_db):
    bad = body(request_id="STORE-BAD", pickup={"plz": "2045"})
    bad["lines"][0]["height_cm"] = 0
    request, errors = parse_request(bad)
    assert request is None
    saved = store.save_rejected(admin_db, bad, errors)
    row = admin_db.execute(
        "SELECT status, pickup_plz, delivery_plz, pickup_date, input_errors FROM quote.rfq "
        "WHERE rfq_id = %s",
        (saved.rfq_id,),
    ).fetchone()
    assert row[:4] == ("REJECTED_INPUT", None, "80331", date(2026, 11, 10))
    assert "DIMENSION_INVALID" in [e["code"] for e in row[4]]
    raw = admin_db.execute(
        "SELECT body FROM bronze.raw_rfq_request WHERE request_id = 'STORE-BAD'"
    ).fetchone()
    assert raw[0] == bad


def test_body_without_request_id_is_stored(api):
    saved = store.save_rejected(api, {"pickup": "Hamburg"}, [])
    request_id, errors = api.execute(
        "SELECT request_id, input_errors FROM quote.rfq WHERE rfq_id = %s", (saved.rfq_id,)
    ).fetchone()
    assert request_id.startswith("NO-ID-") and errors[0]["code"] == "REQUEST_INVALID"


def test_recompute_from_stored_trace(api):
    saved = _save(api, body(request_id="STORE-R", service_levels=["FIXED_DAY"]))
    trace, net = api.execute(
        "SELECT calc_trace, net_amount_eur FROM quote.quote WHERE quote_id = %s",
        (saved.quotes[1].quote_id,),
    ).fetchone()
    again = engine.recompute(trace)
    assert next(o for o in again.options if o.service_level == "FIXED_DAY").net_total == net


# --- performance ---------------------------------------------------------------------------


def test_one_request_under_200_ms_with_warm_snapshot(api):
    request = request_of(body(service_levels=["EXPRESS", "FIXED_DAY"]))
    engine.prepare(api, request, TODAY, CACHE)
    timings = []
    for _ in range(20):
        start = time.perf_counter()
        engine.price(request, engine.prepare(api, request, TODAY, CACHE))
        timings.append(time.perf_counter() - start)
    assert statistics.median(timings) < 0.2, timings
