"""Cross-check: re-price the shipment history with the engine and the reference pricer.

Every historical shipment the pipeline marked clean (silver.shipment_priced dq_status OK)
is priced twice, without the generator's price noise:
  - by the reference pricer of the synthetic data (data_generator/pricing_reference.py),
    written independently from the documents in phase 5;
  - by the pricing engine (pricing_engine.engine.price) with the reference snapshot of the
    ship date read from the database (what phase 6 loaded from the source files).
Each price line type is compared to the cent. A difference is "explained" only if it comes
from a rule phase 7 deliberately changed (docs/pricing_rules.md, decisions 72-74):
  MIN_AFTER_DISCOUNT     minimum charge applied after the discount (decision 72)
  FTL_TOLL_TABLE         full truck without contract: toll from the toll table (decision 73)
  LIST_WITHOUT_CONTRACT  the customer's own or group price list applies without a contract
                         (decision 74)
Everything else must be equal. Waiting time is never quoted and left out of both sides.

Regression allowlist: tests/integration/crosscheck_allowlist.csv lists every expected
difference (shipment, line types, reason, decision). The test fails on any difference not
in the list and on any listed difference that disappeared.

Usage (venv active, database running):
    python scripts/crosscheck_pricing.py                    writes the report
    python scripts/crosscheck_pricing.py --write-allowlist  also rewrites the allowlist
                                                            (only after a deliberate rule change)
Exit code 1 if an unexplained difference is found.
"""

from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.db import connect  # noqa: E402
from data_generator.common import load_config  # noqa: E402
from data_generator.pricing_reference import price as reference_price  # noqa: E402
from data_generator.world import build_world  # noqa: E402
from pricing_engine import engine  # noqa: E402
from pricing_engine.geo import connect_api  # noqa: E402
from pricing_engine.measure import measures_from_totals  # noqa: E402
from pricing_engine.models import QuoteRequest  # noqa: E402
from pricing_engine.reference import Geography, Location, load_snapshot  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "reports" / "phase-07-crosscheck.md"
ALLOWLIST = ROOT / "tests" / "integration" / "crosscheck_allowlist.csv"
DECISIONS = {"MIN_AFTER_DISCOUNT": 72, "FTL_TOLL_TABLE": 73, "LIST_WITHOUT_CONTRACT": 74}
ZERO = Decimal("0.00")
LINE_TYPES = [
    "base_net",
    "discount",
    "net_base",
    "diesel",
    "toll",
    "extras",
    "insurance",
    "net_total",
    "cost_freight",
    "cost_diesel",
    "cost_toll",
    "cost_extras",
    "cost_total",
]


@dataclass
class Summary:
    shipments: int = 0
    compared: Counter = field(default_factory=Counter)
    equal: Counter = field(default_factory=Counter)
    explained: Counter = field(default_factory=Counter)  # (line, reason) -> count
    unexplained: list = field(default_factory=list)
    reasons: Counter = field(default_factory=Counter)  # reason -> shipments
    skipped: Counter = field(default_factory=Counter)
    # every difference: shipment -> {line type: reason or None}
    differences: dict = field(default_factory=lambda: defaultdict(dict))

    @property
    def ok(self) -> bool:
        return not self.unexplained


def _location(plz: str, ref) -> Location:
    p = ref.postcodes[plz]
    return Location(
        plz, "", None, plz[:2], "EXACT", p.island_surcharge, p.island_surcharge, False, None
    )


def engine_request(s) -> QuoteRequest:
    r = s.request
    return QuoteRequest.model_validate(
        {
            "request_id": s.shipment_no,
            "customer_no": s.customer_no,
            "pickup": {"plz": s.from_plz},
            "delivery": {"plz": s.to_plz},
            "pickup_date": s.ship_date.isoformat(),
            "service_levels": [s.service_level],
            # placeholder goods (measures are passed as totals); packages of at most 1,000 kg
            "lines": [
                {
                    "quantity": max(1, -(-int(r.actual_kg) // 1000)),
                    "packaging_code": "OTHER",
                    "length_cm": 1,
                    "width_cm": 1,
                    "height_cm": 1,
                    "total_weight_kg": str(r.actual_kg),
                    "un_numbers": ["1993"] if r.adr else [],
                }
            ],
            "accessorials": {
                "avis": r.avis,
                "tail_lift_pickup": r.tail_lift_pickup,
                "tail_lift_delivery": r.tail_lift_delivery,
                "pallet_exchange": r.pallets_exchanged > 0,
            },
            "goods_value_eur": str(r.goods_value) if r.goods_value is not None else None,
            "insurance": r.goods_value is not None,
        }
    )


def reference_values(res) -> dict[str, Decimal]:
    extras = {k: v for k, v in res.extras.items() if k != "WAITING_TIME"}
    cost_extras = sum(res.cost_extras.values(), ZERO)
    return {
        "base_net": res.base_freight,
        "discount": res.discount,
        "net_base": res.net_freight,
        "diesel": res.diesel,
        "toll": res.toll,
        "extras": sum(extras.values(), ZERO),
        "insurance": res.insurance,
        "net_total": res.net_freight
        + res.diesel
        + res.toll
        + sum(extras.values(), ZERO)
        + res.insurance,
        "cost_freight": res.cost_freight,
        "cost_diesel": res.cost_diesel,
        "cost_toll": res.cost_toll,
        "cost_extras": cost_extras,
        "cost_total": res.cost_total,
    }


def engine_values(option) -> dict[str, Decimal]:
    by = defaultdict(lambda: ZERO)
    for line in option.lines:
        by[line.charge_code] += line.amount
    extras = sum(
        (
            a
            for c, a in by.items()
            if c not in ("BASE_FREIGHT", "MIN_CHARGE", "DISCOUNT", "DIESEL", "TOLL", "INSURANCE")
        ),
        ZERO,
    )
    cost = {c.code: c.amount for c in option.cost.lines}
    cost_extras = sum((a for c, a in cost.items() if c not in ("FREIGHT", "DIESEL", "TOLL")), ZERO)
    return {
        # the reference applies the minimum inside the base freight: compare base + top-up
        "base_net": by["BASE_FREIGHT"] + by["MIN_CHARGE"]
        if not by["DISCOUNT"]
        else by["BASE_FREIGHT"],
        "discount": -by["DISCOUNT"],
        "net_base": option.net_base,
        "diesel": by["DIESEL"],
        "toll": by["TOLL"],
        "extras": extras,
        "insurance": by["INSURANCE"],
        "net_total": option.net_total,
        "cost_freight": cost.get("FREIGHT", ZERO),
        "cost_diesel": cost.get("DIESEL", ZERO),
        "cost_toll": cost.get("TOLL", ZERO),
        "cost_extras": cost_extras,
        "cost_total": option.cost.total if option.cost.total is not None else ZERO,
    }


def explanation(s, option, line_type: str) -> str | None:
    """Why engine and reference may differ on this line, or None."""
    codes = {x.charge_code for x in option.lines}
    has_contract = option.contract_id is not None
    if "MIN_CHARGE" in codes and "DISCOUNT" in codes:
        if line_type in ("base_net", "net_base", "diesel", "toll", "extras", "net_total"):
            return "MIN_AFTER_DISCOUNT"
    if option.service_type == "FTL" and not has_contract and line_type in ("toll", "net_total"):
        return "FTL_TOLL_TABLE"
    if (
        not has_contract
        and option.tariff_id
        and not option.tariff_id.startswith("STD")
        and option.service_type == "GROUPAGE"
    ):
        if line_type not in (
            "cost_freight",
            "cost_diesel",
            "cost_toll",
            "cost_extras",
            "cost_total",
        ):
            return "LIST_WITHOUT_CONTRACT"
    return None


def clean_shipments() -> set[str]:
    """Shipments the pipeline marked clean (read as admin: api_user cannot read silver)."""
    with connect(autocommit=True) as admin:
        rows = admin.execute(
            "SELECT shipment_no FROM silver.shipment_priced WHERE dq_status = 'OK'"
        ).fetchall()
    return {r[0] for r in rows}


def run(conn, ok: set[str]) -> Summary:
    """Price every clean shipment with both pricers; conn is an api_user connection."""
    world = build_world(load_config())
    summary = Summary()
    snapshots: dict = {}
    for s in world.shipments:
        if s.shipment_no not in ok:
            summary.skipped["dq not OK"] += 1
            continue
        req = s.request
        plain = reference_price(world.book, req)
        if s.ship_date not in snapshots:
            snapshots[s.ship_date] = load_snapshot(conn, s.ship_date, today=s.ship_date)
        geo = Geography(
            s.from_plz,
            s.to_plz,
            _location(s.from_plz, world.ref),
            _location(s.to_plz, world.ref),
            req.road_km,
            None,
            req.zone,
            "REFERENCE",
            None,
        )
        snap = snapshots[s.ship_date].with_geography(geo)
        # Customer status is today's (a customer blocked now shipped normally then).
        snap = replace(snap, customers=tuple(replace(c, status="ACTIVE") for c in snap.customers))
        request = engine_request(s)
        pallets = req.pallets_exchanged or s.pallets
        m = measures_from_totals(req.actual_kg, req.volume_m3, req.ldm, pallets, 1, snap)
        result = engine.price(request, snap, measures=m, check_pickup_date=False)
        if result.status != "PRICED":
            summary.unexplained.append(
                (
                    s.shipment_no,
                    "status",
                    result.status,
                    [e.code for e in result.errors + result.unpriced],
                )
            )
            continue
        option = next(o for o in result.options if o.service_level == s.service_level)
        summary.shipments += 1
        ref_v, eng_v = reference_values(plain), engine_values(option)
        reasons_here = set()
        for line in LINE_TYPES:
            summary.compared[line] += 1
            if ref_v[line] == eng_v[line]:
                summary.equal[line] += 1
                continue
            why = explanation(s, option, line)
            summary.differences[s.shipment_no][line] = why
            if why:
                summary.explained[(line, why)] += 1
                reasons_here.add(why)
            else:
                summary.unexplained.append((s.shipment_no, line, ref_v[line], eng_v[line]))
        for why in reasons_here:
            summary.reasons[why] += 1
        if "FTL_TOLL_TABLE" in reasons_here and not any(
            x.charge_code == "TOLL" for x in option.lines
        ):
            summary.reasons["FTL_TOLL_TABLE without a toll table on the date"] += 1
    return summary


def report(summary: Summary) -> str:
    L = [
        "# Phase 7 cross-check: pricing engine vs reference pricer",
        "",
        "Written by `scripts/crosscheck_pricing.py`. Every clean historical shipment",
        "(`silver.shipment_priced` dq OK) priced by the engine (reference data from the",
        "database) and by the independent reference pricer of the synthetic data, both without",
        "the generator's price noise; waiting time left out (never quoted).",
        "",
        f"Shipments compared: **{summary.shipments}**"
        + (
            f" (skipped: {', '.join(f'{k} {v}' for k, v in summary.skipped.items())})"
            if summary.skipped
            else ""
        ),
        "",
        "| Line | Compared | Equal to the cent | Equal % | Explained differences | Unexplained |",
        "|---|---|---|---|---|---|",
    ]
    for line in LINE_TYPES:
        n, eq = summary.compared[line], summary.equal[line]
        expl = sum(v for (lt, _), v in summary.explained.items() if lt == line)
        unexp = sum(1 for u in summary.unexplained if u[1] == line)
        pct = f"{eq / n * 100:.2f}" if n else "-"
        L.append(f"| {line} | {n} | {eq} | {pct} | {expl} | {unexp} |")
    L += [
        "",
        "## Explained differences (rules changed on purpose in phase 7)",
        "",
        "| Reason | Shipments | Rule |",
        "|---|---|---|",
    ]
    rules = {
        "MIN_AFTER_DISCOUNT": "minimum charge after the discount (decision 72); the reference "
        "applies it to the base before the discount (decision 47)",
        "FTL_TOLL_TABLE": "full truck without contract: road km x toll share x toll rate "
        "(decision 73); the reference uses the catalogue 9.5 %",
        "LIST_WITHOUT_CONTRACT": "the customer's own or group price list applies also before "
        "its contract starts (decision 74); the reference uses the standard list without "
        "contract",
    }
    for why, text in rules.items():
        L.append(f"| {why} | {summary.reasons.get(why, 0)} | {text} |")
    missing = summary.reasons.get("FTL_TOLL_TABLE without a toll table on the date", 0)
    L += [
        "",
        f"Of the FTL_TOLL_TABLE shipments, {missing} lie before 2026: no toll table is valid on",
        "their date, so the engine leaves the toll out and sends the quote to review",
        "(REFERENCE_DATA_MISSING); the others differ by the toll amount only.",
    ]
    L += ["", "## Unexplained differences", ""]
    if summary.unexplained:
        L += [f"- {u}" for u in summary.unexplained[:50]]
    else:
        L.append("None: every other line is identical to the cent.")
    return "\n".join(L) + "\n"


def allowlist_rows(summary: Summary) -> list[dict[str, str]]:
    """One row per shipment with explained differences (sorted, stable)."""
    rows = []
    for shipment in sorted(summary.differences):
        lines = summary.differences[shipment]
        reasons = {r for r in lines.values() if r}
        if not reasons or None in lines.values():
            continue
        reason = sorted(reasons)[0] if len(reasons) == 1 else "+".join(sorted(reasons))
        rows.append(
            {
                "shipment_no": shipment,
                "line_types": ";".join(lt for lt in LINE_TYPES if lt in lines),
                "reason": reason,
                "decision": "+".join(str(DECISIONS[r]) for r in sorted(reasons)),
            }
        )
    return rows


def write_allowlist(summary: Summary, path: Path = ALLOWLIST) -> int:
    rows = allowlist_rows(summary)
    lines = ["shipment_no,line_types,reason,decision"]
    lines += [f"{r['shipment_no']},{r['line_types']},{r['reason']},{r['decision']}" for r in rows]
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return len(rows)


def read_allowlist(path: Path = ALLOWLIST) -> dict[str, set[str]]:
    """Shipment -> line types expected to differ."""
    with path.open(encoding="utf-8", newline="") as f:
        return {r["shipment_no"]: set(r["line_types"].split(";")) for r in csv.DictReader(f)}


def compare_with_allowlist(summary: Summary, allowed: dict[str, set[str]]) -> list[str]:
    """Problems: differences not in the allowlist, and listed differences that vanished."""
    problems = []
    for shipment, lines in sorted(summary.differences.items()):
        extra = set(lines) - allowed.get(shipment, set())
        if extra:
            problems.append(f"{shipment}: unexpected difference in {', '.join(sorted(extra))}")
    for shipment, lines in sorted(allowed.items()):
        gone = lines - set(summary.differences.get(shipment, {}))
        if gone:
            problems.append(f"{shipment}: expected difference gone in {', '.join(sorted(gone))}")
    return problems


def main() -> int:
    ok = clean_shipments()
    with connect_api() as conn:
        summary = run(conn, ok)
    text = report(summary)
    REPORT.write_bytes(text.encode("utf-8"))
    print(text)
    if "--write-allowlist" in sys.argv[1:]:
        print(f"Allowlist written: {write_allowlist(summary)} shipments ({ALLOWLIST.name})")
    return 0 if summary.ok else 1


if __name__ == "__main__":
    sys.exit(main())
