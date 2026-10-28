"""Unit tests of the pricing steps on a small fake snapshot (no database).

The fake snapshot (reference.snapshot_builder) holds the rows of the worked example and a
few neighbours; each test changes only what it needs.
"""

from dataclasses import replace
from datetime import date
from decimal import Decimal as D

import pytest

from pricing_engine import base, discount, engine, history, location, service_type, totals
from pricing_engine.measure import measure_goods, measures_from_totals
from pricing_engine.models import QuoteRequest, parse_request
from pricing_engine.reference import (
    Contract,
    Geography,
    Location,
    MarginPolicy,
    Tariff,
    from_json,
    snapshot_builder,
    subset_for,
    to_json,
)

SNAP = snapshot_builder()


def example(**changes) -> dict:
    body = {
        "request_id": "T-1",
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
    body.update(changes)
    return body


def req(**changes) -> QuoteRequest:
    request, errors = parse_request(example(**changes))
    assert not errors, errors
    return request


def standard(result):
    assert result.status == "PRICED", (result.errors, result.unpriced)
    return next(o for o in result.options if o.service_level == "STANDARD")


def amounts(option) -> dict[str, D]:
    return {line.charge_code: line.amount for line in option.lines}


# --- the worked example ------------------------------------------------------------------


def test_worked_example_on_fake_snapshot():
    o = standard(engine.price(req(), SNAP))
    assert amounts(o) == {
        "BASE_FREIGHT": D("379.20"),
        "DISCOUNT": D("-30.34"),
        "DIESEL": D("40.12"),
        "TOLL": D("33.14"),
        "AVIS": D("15.00"),
        "TAIL_LIFT_DELIVERY": D("25.00"),
        "PALLET_EXCHANGE": D("18.00"),
        "INSURANCE": D("18.00"),
    }
    assert (o.net_total, o.vat, o.gross_total) == (D("498.12"), D("94.64"), D("592.76"))
    assert o.cost.total == D("393.37")
    assert f"{o.margin_pct:.1f}" == "21.0"
    assert f"{o.base_per_100kg:.2f}" == "14.54"
    assert o.history.verdict == "WITHIN" and o.history.scope == "CUSTOMER"
    assert o.decision.status == "SHOWN" and o.decision.reasons == ()


def test_vat_is_rounded_once_per_rate_not_per_line():
    o = standard(engine.price(req(), SNAP))
    per_line = sum(
        (x.amount * x.vat_rate / 100).quantize(D("0.01"), "ROUND_HALF_UP") for x in o.lines
    )
    assert per_line == D("94.65") and o.vat == D("94.64")


def test_recompute_from_trace_is_identical():
    result = engine.price(req(service_levels=["EXPRESS"]), SNAP)
    assert engine.same_result(result, engine.recompute(result.trace))


def test_snapshot_json_round_trip_and_subset():
    assert from_json(to_json(SNAP)) == SNAP
    small = subset_for(SNAP, customer_no="4711", from_plz="20457", to_plz="80331", zone=7)
    assert {x.zone for x in small.tariff_lines} == {7}
    assert engine.same_result(engine.price(req(), SNAP), engine.price(req(), small))


# --- step 3 measures ---------------------------------------------------------------------


def test_measures_of_the_example():
    m = measure_goods(req().lines, SNAP)
    assert (m.volume_m3, m.ldm, m.actual_kg) == (D("5.760"), D("1.60"), D(1450))
    assert (m.volume_kg, m.ldm_kg, m.raw_chargeable_kg, m.pallets) == (1440, 2400, 2400, 4)


def test_stackable_goods_halve_the_loading_metres():
    lines = example()["lines"]
    lines[0]["stackable"] = True
    m = measure_goods(req(lines=lines).lines, SNAP)
    assert m.ldm == D("0.80") and m.raw_chargeable_kg == 1450
    assert service_type.chargeable_kg("GROUPAGE", 1450, SNAP) == 1500


def test_chargeable_weight_rounding_groupage_only():
    assert service_type.chargeable_kg("GROUPAGE", 2001, SNAP) == 2100
    assert service_type.chargeable_kg("GROUPAGE", 100, SNAP) == 100  # per shipment, no rounding
    assert service_type.chargeable_kg("GROUPAGE", 101, SNAP) == 200
    assert service_type.chargeable_kg("PART_LOAD", 6001, SNAP) == 6001


# --- step 4 service type and vehicle -----------------------------------------------------


def test_service_type_limits_and_vehicle():
    m = measures_from_totals(D(3000), D(1), D(2), 0, 1, SNAP)  # 2 ldm = 3,000 kg: the limit
    assert service_type.choose(m, False, SNAP).service_type == "GROUPAGE"
    m = measures_from_totals(D(1000), D(1), D(6), 0, 1, SNAP)  # 6 ldm = 9,000 kg chargeable
    assert service_type.choose(m, False, SNAP).service_type == "PART_LOAD"
    m = measures_from_totals(D(3001), D(1), D(2), 0, 1, SNAP)
    assert service_type.choose(m, False, SNAP).service_type == "PART_LOAD"
    m = measures_from_totals(D(16000), D(30), D(12), 0, 1, SNAP)
    choice = service_type.choose(m, False, SNAP)
    assert (choice.service_type, choice.vehicle) == ("FTL", "40t")
    small = measures_from_totals(D(800), D(2), D("2.4"), 0, 1, SNAP)
    assert service_type.choose(small, True, SNAP).vehicle == "7.5t"
    mid = measures_from_totals(D(4000), D(10), D(7), 0, 1, SNAP)
    assert service_type.vehicle_for(mid, SNAP) == "12t"


def test_over_truck_capacity_is_not_priced():
    m = measures_from_totals(D(25000), D(80), D(13), 0, 1, SNAP)
    assert service_type.choose(m, False, SNAP).problem.code == "OVER_TRUCK_CAPACITY"


# --- step 5 location ---------------------------------------------------------------------


def test_zone_edge_distance():
    assert location.near_zone_edge(110, SNAP.zone_bands, D(15)) == 100
    assert location.near_zone_edge(116, SNAP.zone_bands, D(15)) is None
    assert location.near_zone_edge(786, SNAP.zone_bands, D(15)) == 800


def _geo(start_acc="EXACT", end_acc="EXACT", islands=(False, False), km=764, review=False):
    def loc(plz, acc, isl, rev):
        return Location(
            plz,
            "x",
            "Hamburg",
            plz[:2],
            acc,
            isl,
            isl,
            rev,
            "OUT_OF_SCOPE_AUTO_QUOTE" if rev else None,
        )

    return Geography(
        "20457",
        "80331",
        loc("20457", start_acc, islands[0], False),
        loc("80331", end_acc, islands[1], review),
        km,
        D(611),
        7,
        "MAP_FROM_DEPOT",
        "80",
    )


def test_location_review_rules():
    codes = lambda g: [r.code for r in location.review_reasons(g, SNAP)]  # noqa: E731
    assert codes(_geo()) == []
    assert codes(_geo(end_acc="PLZ2_CENTROID")) == ["POSTCODE_PLZ2_CENTROID"]
    assert codes(_geo(end_acc="PLZ3_CENTROID", km=764)) == []  # 36 km from 800
    assert codes(_geo(end_acc="PLZ3_CENTROID", km=790)) == ["POSTCODE_PLZ3_NEAR_ZONE_EDGE"]
    assert codes(_geo(review=True)) == ["POSTCODE_REVIEW_REQUIRED"]


def test_both_ends_on_islands_pay_two_island_surcharges():
    snap = SNAP.with_geography(_geo(islands=(True, True)))
    o = standard(engine.price(req(), snap))
    island = next(x for x in o.lines if x.charge_code == "ISLAND")
    assert (island.quantity, island.amount) == (2, D("90.00"))
    assert {c.code: c.amount for c in o.cost.lines}["ISLAND"] == D("64.00")


# --- step 7 base freight -----------------------------------------------------------------


def test_bracket_edges_2000_and_2001():
    tariff = SNAP.tariffs[0]
    at_2000 = base.groupage_base(SNAP, tariff, 7, 2000)
    assert at_2000.line.source_tariff_line_id == "STD-20260101/7/1500"
    assert at_2000.amount == D("328.00")
    kg = service_type.chargeable_kg("GROUPAGE", 2001, SNAP)
    at_2100 = base.groupage_base(SNAP, tariff, 7, kg)
    assert at_2100.line.source_tariff_line_id == "STD-20260101/7/2000"
    assert at_2100.amount == D("331.80")


def test_per_shipment_bracket_up_to_100_kg():
    tariff = SNAP.tariffs[0]
    assert base.groupage_base(SNAP, tariff, 1, 30).line.amount == D("45.00")
    line = base.groupage_base(SNAP, tariff, 1, 31).line
    assert (line.basis, line.amount, line.source_tariff_line_id) == (
        "FLAT",
        D("48.00"),
        "STD-20260101/1/30",
    )


def test_part_load_and_ftl_km_band_edges():
    assert base.in_km_band(0, 100, 100) and not base.in_km_band(100, 250, 100)
    assert base.in_km_band(100, 250, 101) and base.in_km_band(750, None, 9999)
    pl = base.part_load_base(SNAP, 764, D("4.00"))
    assert (pl.amount, pl.line.rate) == (D("500.00"), D(125))
    ftl = base.ftl_base(SNAP, 50, "40t")  # 50 x 2.60 = 130 < minimum 450
    assert (ftl.line.basis, ftl.amount) == ("FLAT", D("450.00"))


def test_on_request_cell_gives_no_price():
    lines = tuple(
        replace(x, on_request=True, price=None) if x.tariff_line_id == "STD-20260101/7/2000" else x
        for x in SNAP.tariff_lines
    )
    snap = replace(SNAP, tariff_lines=lines)
    result = base.groupage_base(snap, snap.tariffs[0], 7, 2400)
    assert result.line is None and result.reasons[0].code == "ON_REQUEST_PRICE"
    o = standard(engine.price(req(), snap))  # history fallback of the customer's lane
    assert o.price_source == "HISTORY_FALLBACK"
    assert o.lines[0].amount == D("380.88")  # list median 15.87 x 24
    assert {r.code for r in o.decision.reasons} >= {"ON_REQUEST_PRICE", "HISTORY_FALLBACK"}


@pytest.mark.parametrize("enabled, expected", [("0", D("395.00")), ("1", D("392.60"))])
def test_break_weight_rule_both_ways(enabled, expected):
    rules = tuple(
        replace(r, value=D(enabled)) if r.code == "BREAK_WEIGHT_ENABLED" else r for r in SNAP.rules
    )
    snap = replace(SNAP, rules=rules)
    # 2,500 kg: 25 x 15.80 = 395.00; next bracket from 2,600 kg: 26 x 15.10 = 392.60
    assert base.groupage_base(snap, snap.tariffs[0], 7, 2500).amount == expected
    # the example (2,400 kg) is unchanged either way: 26 x 15.10 = 392.60 > 379.20
    assert base.groupage_base(snap, snap.tariffs[0], 7, 2400).amount == D("379.20")


# --- step 8 discount and minimum ---------------------------------------------------------


def test_minimum_charge_applies_after_discount():
    nb = discount.apply(SNAP, D("45.00"), SNAP.contracts[0], D("45.00"))
    assert (nb.discount, nb.minimum_line.amount, nb.net_base) == (D("3.60"), D("3.60"), D("45.00"))
    nb = discount.apply(SNAP, D("60.00"), SNAP.contracts[0], D("45.00"))
    assert nb.minimum_line is None and nb.net_base == D("55.20")


def test_zero_discount_has_no_line():
    zero = replace(SNAP.contracts[0], discount_pct=D(0))
    nb = discount.apply(SNAP, D("379.20"), zero, D("45.00"))
    assert nb.discount_line is None and nb.net_base == D("379.20")


# --- steps 9-11 surcharges, diesel, toll -------------------------------------------------


def test_insurance_below_minimum():
    o = standard(engine.price(req(goods_value_eur=5000), SNAP))
    ins = next(x for x in o.lines if x.charge_code == "INSURANCE")
    assert (ins.amount, ins.basis) == (D("10.00"), "FLAT")


def test_adr_and_service_levels():
    lines = example()["lines"]
    lines[0]["un_numbers"] = ["1993"]
    result = engine.price(req(lines=lines, service_levels=["EXPRESS", "FIXED_DAY"]), SNAP)
    by_level = {o.service_level: amounts(o) for o in result.options}
    assert by_level["STANDARD"]["ADR"] == D("72.00")  # 3.00 x 24
    assert by_level["EXPRESS"]["EXPRESS"] == D("122.10")  # 35 % of 348.86
    assert by_level["FIXED_DAY"]["FIXED_DAY"] == D("20.00")
    assert [o.service_level for o in result.options] == ["STANDARD", "EXPRESS", "FIXED_DAY"]


def test_diesel_fixed_and_provisional():
    fixed = replace(SNAP.contracts[0], diesel_mode="FIXED", diesel_fixed_pct=D("9.5"))
    o = standard(engine.price(req(), replace(SNAP, contracts=(fixed,))))
    assert amounts(o)["DIESEL"] == D("33.14")
    late = replace(SNAP, price_date=date(2026, 12, 8))
    result = engine.price(req(pickup_date="2026-12-08"), late)
    assert "DIESEL_PROVISIONAL" in [w.code for w in result.warnings]
    assert amounts(standard(result))["DIESEL"] == D("40.12")  # October index used


@pytest.mark.parametrize(
    "mode, value, expected",
    [
        ("INCLUDED", None, None),
        ("PER_KM", D("0.047"), D("35.91")),
        ("PERCENT", D("10"), D("34.89")),
    ],
)
def test_contract_toll_modes(mode, value, expected):
    contract = replace(SNAP.contracts[0], toll_mode=mode, toll_value=value)
    o = standard(engine.price(req(), replace(SNAP, contracts=(contract,))))
    assert amounts(o).get("TOLL") == expected


def test_guest_ftl_toll_from_the_toll_table():
    guest = req(customer_no=None, guest={"email": "a@example.org"}, dedicated_truck=True)
    o = standard(engine.price(guest, SNAP))
    assert (o.service_type, o.vehicle) == ("FTL", "7.5t")
    toll = next(x for x in o.lines if x.charge_code == "TOLL")
    assert toll.rate == D("0.9") * D("17.40") / 100 and toll.amount == D("119.64")  # 0.1566 x 764


# --- steps 14-16 margin, history, decision -----------------------------------------------


def _with_lane(**values):
    rows = tuple(replace(h, **values) for h in SNAP.lane_history)
    return replace(SNAP, lane_history=rows)


def test_history_below_and_above():
    o = standard(engine.price(req(), _with_lane(p10=D("14.80"), median=D("15"), p90=D("16"))))
    assert o.history.verdict == "BELOW" and o.decision.status == "PENDING_APPROVAL"
    assert "HISTORY_BELOW" in [r.code for r in o.decision.reasons]
    o = standard(engine.price(req(), _with_lane(p10=D("12"), median=D("13"), p90=D("14"))))
    assert o.history.verdict == "ABOVE"


def test_all_scope_compares_list_price_before_discount():
    rows = tuple(h for h in SNAP.lane_history if h.scope == "ALL")
    o = standard(engine.price(req(), replace(SNAP, lane_history=rows)))
    assert (o.history.scope, o.history.compared) == ("ALL", "STANDARD_EQUIVALENT")
    assert o.history.value == D("15.80") and o.history.verdict == "WITHIN"


def _own_list(factor: str, skip_zone: int | None = None):
    """SNAP plus an own price list of 4711: every standard price x factor."""
    own = Tariff("KT-4711-20260101", "KT-4711", "CUSTOMER", "4711", date(2026, 1, 1), None, D(45))
    lines = tuple(
        replace(
            line,
            tariff_line_id=line.tariff_line_id.replace(line.tariff_id, own.tariff_id),
            tariff_id=own.tariff_id,
            price=(line.price * D(factor)).quantize(D("0.01")),
        )
        for line in SNAP.tariff_lines
        if line.zone != skip_zone
    )
    rows = tuple(h for h in SNAP.lane_history if h.scope == "ALL")
    return replace(
        SNAP,
        tariffs=SNAP.tariffs + (own,),
        tariff_lines=SNAP.tariff_lines + lines,
        lane_history=rows,
    )


def test_all_scope_converts_own_list_price_to_standard_terms():
    # decision 90: 15.80 x 0.90 = 14.22 per 100 kg on the own list is 15.80 in standard terms
    o = standard(engine.price(req(), _own_list("0.90")))
    assert o.lines[0].rate == D("14.22")
    assert (o.history.compared, o.history.value, o.history.verdict) == (
        "STANDARD_EQUIVALENT",
        D("15.80"),
        "WITHIN",
    )


def test_standard_equivalent_cases():
    snap = _own_list("0.90", skip_zone=7)
    std_id = SNAP.tariffs[0].tariff_id
    assert history.standard_equivalent(snap, None, 7, 2400, D("379.20")) == D("379.20")
    assert history.standard_equivalent(snap, std_id, 7, 2400, D("379.20")) == D("379.20")
    # 24 x 14.22 = 341.28 on the own list = 24 x 15.80 = 379.20 on the standard list
    own = _own_list("0.90")
    assert history.standard_equivalent(own, "KT-4711-20260101", 7, 2400, D("341.28")) == D("379.20")
    # the own list has no price for zone 7: no fair comparison
    assert history.standard_equivalent(snap, "KT-4711-20260101", 7, 2400, D(100)) is None


def test_per_shipment_price_has_no_history():
    assert (
        history.check(
            SNAP,
            customer_no="4711",
            from_plz="20457",
            to_plz="80331",
            service_type="GROUPAGE",
            chargeable_kg=80,
            ldm=D("0.4"),
            road_km=764,
            standard_base=D(52),
            net_base=D(52),
        ).verdict
        == "NO_HISTORY"
    )


def test_margin_floor_gross_limit_and_auto_switch():
    strict = tuple(
        MarginPolicy(m.service_type, D(30), D(500), m.approval_role, m.valid_from)
        for m in SNAP.margin_policies
    )
    settings = (
        ("validity_days", "14"),
        ("auto_quote_enabled", "false"),
        ("guest_price_mode", "STANDARD_TARIFF_ONLY"),
    )
    o = standard(engine.price(req(), replace(SNAP, margin_policies=strict, settings=settings)))
    assert {r.code for r in o.decision.reasons} == {
        "MARGIN_BELOW_FLOOR",
        "GROSS_ABOVE_AUTO_LIMIT",
        "AUTO_QUOTE_DISABLED",
    }


def test_margin_is_unrounded():
    assert totals.margin_pct(D("498.12"), D("393.37")) > D("21.029")
    assert totals.margin_pct(D("0"), D("10")) is None


# --- out of scope, unpriced ---------------------------------------------------------------


def test_out_of_scope_requests():
    assert engine.price(req(temperature_controlled=True), SNAP).unpriced[0].code == "OUT_OF_SCOPE"
    assert engine.price(req(customer_no="5382"), SNAP).unpriced[0].code == "OUT_OF_SCOPE"
    foreign = req(delivery={"plz": "6691", "country": "AT"})
    assert engine.price(foreign, SNAP).status == "NEEDS_APPROVAL"


def test_no_price_list_and_no_history():
    snap = replace(SNAP, tariffs=(), lane_history=())
    result = engine.price(req(), snap)
    assert result.status == "NEEDS_APPROVAL"
    assert result.unpriced[-1].code == "NO_TARIFF_NO_HISTORY"


def test_multiple_price_lists_on_one_level():
    second = replace(SNAP.tariffs[0], tariff_id="STD-20260601")
    result = engine.price(req(), replace(SNAP, tariffs=SNAP.tariffs + (second,)))
    assert result.unpriced[0].code == "MULTIPLE_TARIFFS"


def test_contract_terms_from_contract_table():
    assert isinstance(SNAP.contracts[0], Contract)


# --- step 1 validation -------------------------------------------------------------------


@pytest.mark.parametrize(
    "pickup, code",
    [
        ("2026-11-14", "PICKUP_NOT_WORKING_DAY"),  # Saturday
        ("2026-12-25", "PICKUP_NOT_WORKING_DAY"),  # Christmas
        ("2026-10-26", "PICKUP_IN_PAST"),
    ],
)
def test_pickup_date_checks(pickup, code):
    snap = replace(SNAP, price_date=date.fromisoformat(pickup))
    result = engine.price(req(pickup_date=pickup), snap)
    assert result.status == "REJECTED_INPUT" and result.errors[0].code == code


def test_regional_holiday_of_the_pickup_state():
    # 2026-11-18 is Buss- und Bettag, a holiday only in Saxony
    saxony = replace(SNAP.geography[0], start=replace(SNAP.geography[0].start, state="Sachsen"))
    snap = replace(SNAP, price_date=date(2026, 11, 18)).with_geography(saxony)
    assert (
        engine.price(req(pickup_date="2026-11-18"), snap).errors[0].code == "PICKUP_NOT_WORKING_DAY"
    )
    hamburg = replace(SNAP, price_date=date(2026, 11, 18))
    assert engine.price(req(pickup_date="2026-11-18"), hamburg).status == "PRICED"


def test_size_weight_and_packaging_limits():
    lines = [
        {
            "quantity": 1,
            "packaging_code": "CRATE",
            "length_cm": 1400,
            "width_cm": 80,
            "height_cm": 280,
            "total_weight_kg": 12000,
        }
    ]
    codes = [e.code for e in engine.price(req(lines=lines), SNAP).errors]
    assert codes.count("DIMENSION_TOO_LARGE") == 2
    assert "PACKAGING_UNKNOWN" in codes and "WEIGHT_TOO_HIGH" in codes


@pytest.mark.parametrize(
    "change, code",
    [
        ({"insurance": True, "goods_value_eur": None}, "INSURANCE_NEEDS_GOODS_VALUE"),
        ({"customer_no": None}, "CONTACT_MISSING"),
        (
            {
                "lines": [
                    {
                        "quantity": 1,
                        "packaging_code": "EUP",
                        "length_cm": 0,
                        "width_cm": 80,
                        "height_cm": 100,
                        "total_weight_kg": 100,
                    }
                ]
            },
            "DIMENSION_INVALID",
        ),
        (
            {
                "lines": [
                    {
                        "quantity": 1,
                        "packaging_code": "EUP",
                        "length_cm": 120,
                        "width_cm": 80,
                        "height_cm": 100,
                        "total_weight_kg": 100,
                        "adr_class": "3",
                    }
                ]
            },
            "ADR_NEEDS_UN_NUMBERS",
        ),
    ],
)
def test_request_model_errors_have_codes(change, code):
    request, errors = parse_request(example(**change))
    assert request is None and code in [e.code for e in errors]


def test_unknown_customer_and_service_level():
    codes = [
        e.code for e in engine.price(req(customer_no="0000", service_levels=["NIGHT"]), SNAP).errors
    ]
    assert codes == ["SERVICE_LEVEL_UNKNOWN", "CUSTOMER_UNKNOWN"]
