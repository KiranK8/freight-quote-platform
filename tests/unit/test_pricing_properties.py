"""Property tests (Hypothesis): rules that must hold for every request, not only examples.

Hypothesis generates hundreds of random shipments (goods lines, options, service
levels) and checks each rule; a failing case is shrunk to the smallest example.
Properties:
  - chargeable weight >= actual weight; more weight never lowers the chargeable weight
  - net total = sum of the lines; gross = net + VAT; every amount has 2 decimals
  - pricing the same request twice gives an identical result
"""

from dataclasses import replace
from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from pricing_engine import engine, service_type
from pricing_engine.measure import measure_goods
from pricing_engine.models import QuoteRequest
from pricing_engine.reference import CostRate, TariffLine, snapshot_builder

BRACKETS = [
    (0, 30),
    (30, 50),
    (50, 100),
    (100, 200),
    (200, 300),
    (300, 500),
    (500, 750),
    (750, 1000),
    (1000, 1500),
    (1500, 2000),
    (2000, 2500),
    (2500, 3000),
]
PRICES = [
    "45.00",
    "48.00",
    "52.00",
    "38.10",
    "31.00",
    "25.10",
    "20.30",
    "17.30",
    "16.90",
    "16.40",
    "15.80",
    "15.10",
]


def full_snapshot():
    """The fake snapshot with every zone 7 bracket of the standard list and its cost."""
    base = snapshot_builder()
    lines, costs = [], []
    for (kg_from, kg_to), price in zip(BRACKETS, PRICES, strict=True):
        unit = "PER_SHIPMENT" if kg_to <= 100 else "PER_100KG"
        lines.append(
            TariffLine(
                f"STD-20260101/7/{kg_from}",
                "STD-20260101",
                7,
                kg_from,
                kg_to,
                unit,
                D(price),
                False,
                None,
            )
        )
        costs.append(
            CostRate(
                "GROUPAGE",
                "SUB1",
                7,
                kg_from,
                kg_to,
                None,
                None,
                None,
                unit,
                (D(price) * D("0.7532")).quantize(D("0.01")),
                base.price_date,
                None,
            )
        )
    ftl_costs = tuple(c for c in base.cost_rates if c.service_type == "FTL")
    return replace(base, tariff_lines=tuple(lines), cost_rates=tuple(costs) + ftl_costs)


SNAP = full_snapshot()

line_strategy = st.fixed_dictionaries(
    {
        "quantity": st.integers(1, 6),
        "packaging_code": st.sampled_from(["EUP", "HALF_PAL", "CARTON", "OTHER"]),
        "length_cm": st.integers(20, 240),
        "width_cm": st.integers(20, 240),
        "height_cm": st.integers(10, 250),
        "weight_per_unit_kg": st.decimals("0.5", "1500", places=1),
        "stackable": st.booleans(),
    }
)

request_strategy = st.fixed_dictionaries(
    {
        "lines": st.lists(line_strategy, min_size=1, max_size=3),
        "accessorials": st.fixed_dictionaries(
            {
                "avis": st.booleans(),
                "tail_lift_pickup": st.booleans(),
                "tail_lift_delivery": st.booleans(),
                "pallet_exchange": st.booleans(),
            }
        ),
        "service_levels": st.lists(
            st.sampled_from(["EXPRESS", "FIXED_DAY", "FIXED_TIME"]), max_size=3
        ),
        "goods_value_eur": st.one_of(st.none(), st.decimals("1", "200000", places=2)),
        "dedicated_truck": st.booleans(),
        "customer_no": st.sampled_from(["4711", None]),
    }
)


def build(data: dict) -> QuoteRequest:
    body = {
        "request_id": "P-1",
        "pickup": {"plz": "20457"},
        "delivery": {"plz": "80331"},
        "pickup_date": "2026-11-10",
        **data,
        "insurance": data["goods_value_eur"] is not None,
    }
    if body["customer_no"] is None:
        body["guest"] = {"email": "guest@example.org"}
    return QuoteRequest.model_validate(body)


@settings(max_examples=200, deadline=None)
@given(st.lists(line_strategy, min_size=1, max_size=3), st.decimals("0.1", "500", places=1))
def test_chargeable_weight_never_below_actual_and_monotonic(lines, extra_kg):
    request = build(
        {
            "lines": lines,
            "accessorials": {},
            "service_levels": [],
            "goods_value_eur": None,
            "dedicated_truck": False,
            "customer_no": "4711",
        }
    )
    m = measure_goods(request.lines, SNAP)
    assert m.raw_chargeable_kg >= m.actual_kg
    for stype in ("GROUPAGE", "PART_LOAD", "FTL"):
        assert service_type.chargeable_kg(stype, m.raw_chargeable_kg, SNAP) >= m.actual_kg
    heavier = [dict(x) for x in lines]
    heavier[0]["weight_per_unit_kg"] = heavier[0]["weight_per_unit_kg"] + extra_kg
    m2 = measure_goods(
        build(
            {
                "lines": heavier,
                "accessorials": {},
                "service_levels": [],
                "goods_value_eur": None,
                "dedicated_truck": False,
                "customer_no": "4711",
            }
        ).lines,
        SNAP,
    )
    assert m2.raw_chargeable_kg >= m.raw_chargeable_kg
    for stype in ("GROUPAGE", "PART_LOAD", "FTL"):
        assert service_type.chargeable_kg(
            stype, m2.raw_chargeable_kg, SNAP
        ) >= service_type.chargeable_kg(stype, m.raw_chargeable_kg, SNAP)


@settings(max_examples=200, deadline=None)
@given(request_strategy)
def test_totals_are_consistent_and_pricing_is_repeatable(data):
    request = build(data)
    result = engine.price(request, SNAP)
    assert engine.same_result(result, engine.price(request, SNAP))
    for o in result.options:
        assert o.net_total == sum(x.amount for x in o.lines)
        assert o.gross_total == o.net_total + o.vat
        for amount in [o.net_total, o.vat, o.gross_total, *(x.amount for x in o.lines)]:
            assert amount.as_tuple().exponent == -2, amount
        if o.cost.total is not None:
            assert o.cost.total == sum(c.amount for c in o.cost.lines)
        assert o.decision.status in ("SHOWN", "PENDING_APPROVAL")
        assert (o.decision.status == "SHOWN") == (not o.decision.reasons)
