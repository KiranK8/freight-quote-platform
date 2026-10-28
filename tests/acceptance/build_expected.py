"""Expected answers of the acceptance cases from independent sources (no engine code).

REFERENCE  the reference pricer of the synthetic data (data_generator/pricing_reference.py,
           quote_rules=True) on the generator's price book, measures from the documented
           formulas (docs/pricing_rules.md, step 3) with packaging defaults from
           ref.packaging_type, zone and road km from the phase 4 geo module on the generator's
           postcode list, history from data/ground_truth/lane_history_expected.csv, decision
           from the margin policy in config/business_rules.yaml
HAND       docs/acceptance/hand_checks.xlsx (tests/acceptance/build_hand_checks.py)
BASELINE   reviewed engine output (docs/acceptance/baseline_review.md); kept as it is

Usage (venv active, database running for the generator's reference data):
    python -m tests.acceptance.build_expected
Writes tests/acceptance/expected/quote_expected.csv; BASELINE and HAND rows already in the
file are kept unless --hand is given (then HAND rows come from build_hand_checks).
"""

from __future__ import annotations

import csv
import io
import json
import sys
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

from data_generator.common import load_config, money
from data_generator.pricing_reference import Request, price, standard_factor
from data_generator.reference import MemoryGeoRepository
from data_generator.world import World, build_world
from pricing_engine.geo import distance_km, zone_for

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXPECTED = HERE / "expected" / "quote_expected.csv"
COLUMNS = [
    "case_id",
    "option",
    "request_status",
    "status",
    "price_source",
    "service_type",
    "vehicle",
    "zone",
    "road_km",
    "chargeable_kg",
    "history_scope",
    "history_verdict",
    "lines",
    "net",
    "vat",
    "gross",
    "margin_pct",
    "decision_reasons",
    "warnings",
    "review_item",
    "source",
    "source_note",
]
HUNDRED = Decimal(100)
LEVEL_ORDER = ["STANDARD", "EXPRESS", "FIXED_DAY", "FIXED_TIME"]


def load_cases() -> dict:
    return yaml.safe_load((HERE / "cases.yaml").read_text(encoding="utf-8"))


def body_of(case_id: str) -> dict:
    return json.loads((HERE / "requests" / f"{case_id}.json").read_text(encoding="utf-8"))


def _rules() -> dict:
    return yaml.safe_load((ROOT / "config" / "business_rules.yaml").read_text(encoding="utf-8"))


def measures(world: World, body: dict) -> dict:
    """Step 3 by the documented formulas; missing sizes from the packaging type."""
    rules = world.ref.rules
    volume = ldm = actual = Decimal(0)
    pallets = 0
    for line in body["lines"]:
        pack = world.ref.packaging[line["packaging"]]
        q = Decimal(line["quantity"])
        length = Decimal(str(line.get("length_cm") or pack.length_cm))
        width = Decimal(str(line.get("width_cm") or pack.width_cm))
        height = Decimal(str(line.get("height_cm") or pack.max_height_cm))
        stackable = line.get("stackable")
        if stackable is None:
            stackable = pack.default_stackable
        volume += length * width * height / Decimal(1_000_000) * q
        floor = length * width / Decimal(10_000) / rules["LDM_DIVISOR"] * q
        ldm += floor * (rules["STACKABLE_LDM_FACTOR"] if stackable else 1)
        if line.get("total_weight_kg") is not None:
            actual += Decimal(str(line["total_weight_kg"]))
        else:
            actual += Decimal(str(line["weight_per_unit_kg"])) * q
        if pack.counts_as_pallet:
            pallets += line["quantity"]
    return {
        "volume": volume.quantize(Decimal("0.001"), ROUND_HALF_UP),
        "ldm": ldm.quantize(Decimal("0.01"), ROUND_HALF_UP),
        "actual": actual,
        "pallets": pallets,
    }


def history(
    world: World,
    lanes: list[dict],
    customer: str | None,
    from_plz: str,
    to_plz: str,
    res,
    ldm: Decimal,
    km: int,
    day,
    zone: int,
) -> tuple[str, str]:
    stype, kg = res.service_type, res.chargeable_kg
    if stype == "GROUPAGE" and kg <= 100:
        return "", "NO_HISTORY"
    value = Decimal(kg) if stype == "GROUPAGE" else ldm
    band = next(
        (
            code
            for code, _m, low, high in world.ref.history_bands[stype]
            if value > low and (high is None or value <= high)
        ),
        None,
    )
    key = (from_plz[:2], to_plz[:2], stype, band)
    rows = [
        r for r in lanes if (r["from_plz2"], r["to_plz2"], r["service_type"], r["band_code"]) == key
    ]
    own = [
        r for r in rows if r["scope"] == "CUSTOMER" and customer and r["customer_no"] == customer
    ]
    row = own[0] if own else next((r for r in rows if r["scope"] == "ALL"), None)
    if row is None:
        return "", "NO_HISTORY"
    unit = Decimal(km) if stype == "FTL" else Decimal(kg) / HUNDRED
    if row["scope"] == "CUSTOMER":
        measure, low, high = res.net_freight / unit, Decimal(row["p10"]), Decimal(row["p90"])
    else:
        # decision 90: the base before discount in standard-list terms
        factor = standard_factor(world.book, res.tariff_id, day, zone, kg)
        if factor is None or not row["list_p10"]:
            return "", "NO_HISTORY"
        measure, low, high = (
            res.base_freight * factor / unit,
            Decimal(row["list_p10"]),
            Decimal(row["list_p90"]),
        )
    verdict = "BELOW" if measure < low else "ABOVE" if measure > high else "WITHIN"
    return row["scope"], verdict


def reference_rows(world: World, case: dict, lanes: list[dict], rules: dict) -> list[dict]:
    body = body_of(case["id"])
    auth = case["auth"]
    customer = auth.get("customer_id") if auth["kind"] == "CUSTOMER" else None
    m = measures(world, body)
    geo = MemoryGeoRepository(world.ref)
    from_plz, to_plz = body["pickup"]["plz"], body["delivery"]["plz"]
    day = __import__("datetime").date.fromisoformat(body["pickup"]["date"])
    zone = zone_for(geo, from_plz, to_plz, on_date=day)
    km = distance_km(geo, from_plz, to_plz, day).km
    extras = body.get("extras", {})
    island = (
        world.ref.postcodes[from_plz].island_surcharge
        or world.ref.postcodes[to_plz].island_surcharge
    )
    insured = body.get("insurance_requested")
    levels = [x for x in LEVEL_ORDER if x in {"STANDARD", *body.get("service_levels", [])}]
    previous = (day.replace(day=1) - timedelta(days=1)).replace(day=1)
    status_of = {c.customer_no: c.status for c in world.customers}
    out = []
    for level in levels:
        req = Request(
            ship_date=day,
            customer_no=customer,
            from_plz=from_plz,
            to_plz=to_plz,
            zone=zone.zone,
            road_km=km,
            actual_kg=m["actual"],
            volume_m3=m["volume"],
            ldm=m["ldm"],
            service_level=level,
            pallets_exchanged=m["pallets"] if extras.get("pallet_exchange") else 0,
            avis=bool(extras.get("avis")),
            tail_lift_pickup=bool(extras.get("tail_lift_pickup")),
            tail_lift_delivery=bool(extras.get("tail_lift_delivery")),
            adr=bool(body.get("adr")),
            island=island,
            goods_value=Decimal(str(body["goods_value_eur"])) if insured else None,
        )
        res = price(world.book, req, quote_rules=True)
        lines = {"BASE_FREIGHT": res.tariff_base}
        if res.discount:
            lines["DISCOUNT"] = -res.discount
        if res.min_top_up:
            lines["MIN_CHARGE"] = res.min_top_up
        lines["DIESEL"] = res.diesel
        if res.toll:
            lines["TOLL"] = res.toll
        lines.update(res.extras)
        if res.insurance:
            lines["INSURANCE"] = res.insurance
        net = res.net_total
        vat = money(net * Decimal("19") / HUNDRED)
        gross = net + vat
        margin = (net - res.cost_total) / net * HUNDRED
        scope, verdict = history(
            world, lanes, customer, from_plz, to_plz, res, m["ldm"], km, day, zone.zone
        )
        policy = rules["margin_policy"][res.service_type]["versions"][-1]
        reasons = []
        if margin < Decimal(str(policy["min_margin_pct"])):
            reasons.append("MARGIN_BELOW_FLOOR")
        if gross > Decimal(str(policy["max_auto_quote_eur"])):
            reasons.append("GROSS_ABOVE_AUTO_LIMIT")
        if verdict in ("BELOW", "ABOVE"):
            reasons.append(f"HISTORY_{verdict}")
        warnings = ["WAITING_TIME_NOT_QUOTED"]
        if res.diesel_month != previous:
            warnings.append("DIESEL_PROVISIONAL")
        if customer and status_of.get(customer) == "INACTIVE":
            warnings.append("CUSTOMER_INACTIVE")
        status = "PENDING_APPROVAL" if reasons else "SHOWN"
        out.append(
            {
                "case_id": case["id"],
                "option": level,
                "request_status": "PRICED",
                "status": status,
                "price_source": "TARIFF",
                "service_type": res.service_type,
                "vehicle": "",
                "zone": str(zone.zone),
                "road_km": str(km),
                "chargeable_kg": str(res.chargeable_kg),
                "history_scope": scope,
                "history_verdict": verdict,
                "lines": "|".join(f"{k}={v}" for k, v in lines.items()),
                "net": str(net),
                "vat": str(vat),
                "gross": str(gross),
                "margin_pct": str(margin.quantize(Decimal("0.1"), ROUND_HALF_UP)),
                "decision_reasons": "|".join(sorted(reasons)),
                "warnings": "|".join(sorted(warnings)),
                "review_item": "QUOTE:PENDING_APPROVAL" if reasons else "",
                "source": "REFERENCE",
                "source_note": "reference pricer (quote_rules), lane_history_expected.csv, "
                "margin policy",
            }
        )
    return out


def read_expected() -> list[dict]:
    if not EXPECTED.exists():
        return []
    with EXPECTED.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_expected(rows: list[dict]) -> None:
    order = {c["id"]: i for i, c in enumerate(load_cases()["cases"])}
    rows = sorted(
        rows,
        key=lambda r: (
            order.get(r["case_id"], 999),
            LEVEL_ORDER.index(r["option"]) if r["option"] in LEVEL_ORDER else 9,
        ),
    )
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, "") for c in COLUMNS})
    EXPECTED.parent.mkdir(parents=True, exist_ok=True)
    EXPECTED.write_bytes(buf.getvalue().encode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    cases = load_cases()["cases"]
    world = build_world(load_config())
    lanes = list(
        csv.DictReader(
            (ROOT / "data" / "ground_truth" / "lane_history_expected.csv").open(encoding="utf-8")
        )
    )
    rules = _rules()
    kept = [r for r in read_expected() if r["source"] in ("BASELINE", "HAND")]
    if "--hand" in args:
        from tests.acceptance.build_hand_checks import hand_rows

        kept = [r for r in kept if r["source"] != "HAND"] + hand_rows()
    rows = list(kept)
    for case in cases:
        if case["source"] == "REFERENCE":
            rows += reference_rows(world, case, lanes, rules)
    write_expected(rows)
    counts = {
        s: sum(1 for r in rows if r["source"] == s) for s in ("REFERENCE", "HAND", "BASELINE")
    }
    print(f"written {EXPECTED.relative_to(ROOT)}: {len(rows)} rows {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
