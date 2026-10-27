"""Command line for the pricing engine.

Usage (from the project root, venv active):
    python -m pricing_engine.cli price pricing_engine/examples/request_4711.json
    python -m pricing_engine.cli price pricing_engine/examples/request_4711.json --save
    python -m pricing_engine.cli explain Q-2026-000001 [--version 1]

price    prices the request (STANDARD and the requested service levels) and prints the
         options as a table; --save stores request and quotes (pricing_engine/store.py)
explain  reads a saved quote and explains its calculation from the stored trace, and
         checks that recalculating from the trace gives the same amounts
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from pricing_engine import engine, store
from pricing_engine.geo import connect_api
from pricing_engine.models import QuoteOption, QuoteResult, parse_request
from pricing_engine.rounding import round_to
from pricing_engine.trace import explain


def _option_table(o: QuoteOption) -> list[str]:
    out = [
        f"Option {o.service_level}: {o.service_type}"
        + (f" ({o.vehicle})" if o.vehicle else "")
        + f", zone {o.zone}, {o.road_km} km, price list {o.tariff_id or '-'}"
        + f", contract {o.contract_id or '-'}, source {o.price_source}",
        f"  {'Charge':<20} {'Description':<44} {'Amount':>10}  VAT",
    ]
    for line in o.lines:
        out.append(
            f"  {line.charge_code:<20} {line.description[:44]:<44} {line.amount:>10}  "
            f"{line.vat_rate}%"
        )
    out += [
        f"  {'Net':<65} {o.net_total:>10}",
        f"  {'VAT':<65} {o.vat:>10}",
        f"  {'Gross':<65} {o.gross_total:>10}",
        f"  Cost {o.cost.total if o.cost.total is not None else '-'} ({o.cost.sub_id or '-'}), "
        f"margin {o.margin_display} %, net base per 100 kg "
        f"{'-' if o.base_per_100kg is None else round_to(o.base_per_100kg, 2)}",
    ]
    h = o.history
    if h.scope:
        out.append(
            f"  History {h.verdict}: {round_to(h.value, 2)} vs p10 {h.p10} / median {h.median} / "  # type: ignore[arg-type]
            f"p90 {h.p90} (n {h.n}, {h.scope}, band {h.band_code})"
        )
    else:
        out.append(f"  History {h.verdict}")
    out.append(f"  Decision: {o.decision.status}")
    for r in o.decision.reasons:
        out.append(f"    - {r.code}: {r.message}")
    return out


def print_result(result: QuoteResult) -> None:
    print(
        f"Request {result.request_id}: {result.status} (price date {result.price_date}, "
        f"engine {result.engine_version})"
    )
    for e in result.errors:
        print(f"  ERROR {e.code}: {e.message}")
    for u in result.unpriced:
        print(f"  NOT PRICED {u.code}: {u.message}")
    if result.measures:
        m = result.measures
        print(
            f"  Measures: {m.volume_m3} m3, {m.ldm} ldm, actual {m.actual_kg} kg, chargeable "
            f"{m.chargeable_kg} kg, {m.pallets} pallets"
        )
    for w in result.warnings:
        print(f"  Note {w.code}: {w.message}")
    for o in result.options:
        print()
        print("\n".join(_option_table(o)))


def cmd_price(args: argparse.Namespace) -> int:
    body = json.loads(Path(args.file).read_text(encoding="utf-8"))
    request, errors = parse_request(body)
    if request is None:
        for e in errors:
            print(f"ERROR {e.code} ({e.field}): {e.message}")
        if args.save:
            with connect_api() as conn:
                saved = store.save_rejected(conn, body, errors)
            state = "Saved" if saved.created else "Already saved"
            print(f"{state} as rejected request (rfq {saved.rfq_id}, REJECTED_INPUT).")
        return 1
    today = date.fromisoformat(args.today) if args.today else None
    with connect_api() as conn:
        snap = engine.prepare(conn, request, today)
        result = engine.price(request, snap)
        print_result(result)
        if args.save:
            saved = store.save(conn, request, result, snap, body)
            print()
            if not saved.created:
                print(f"Already saved (rfq {saved.rfq_id}); nothing written.")
            elif saved.request_status == "REJECTED_INPUT":
                print(f"Saved as rejected request (rfq {saved.rfq_id}, REJECTED_INPUT).")
            for q in saved.quotes:
                token = f", public token {q.public_token[:8]}..." if q.public_token else ""
                print(
                    f"Saved {q.quote_id} version {q.version} ({q.service_level}, {q.status}{token})"
                )
            if saved.review_items:
                print(f"Review items written: {saved.review_items}")
    return 0 if result.status != "REJECTED_INPUT" else 1


def cmd_explain(args: argparse.Namespace) -> int:
    with connect_api() as conn:
        query = (
            "SELECT version, service_level, calc_trace, net_amount_eur, gross_amount_eur, "
            "status FROM quote.quote WHERE quote_id = %s"
        )
        params: tuple = (args.quote_id,)
        if args.version:
            query += " AND version = %s"
            params += (args.version,)
        row = conn.execute(query + " ORDER BY version DESC LIMIT 1", params).fetchone()
    if row is None:
        print(f"Quote {args.quote_id} not found.")
        return 1
    version, level, trace, net, gross, status = row
    print(f"{args.quote_id} version {version}, {level}: net {net}, gross {gross}, {status}")
    for line in explain(trace, option=level):
        print(line)
    again = engine.recompute(trace)
    option = next((o for o in again.options if o.service_level == level), None)
    same = option is not None and (option.net_total, option.gross_total) == (net, gross)
    print(
        f"Recalculated from the trace: {'identical' if same else 'DIFFERENT'} "
        f"({option.net_total if option else '-'} net)."
    )
    return 0 if same else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m pricing_engine.cli",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("price", help="price a request (JSON file)")
    p.add_argument("file")
    p.add_argument("--save", action="store_true", help="store request and quotes")
    p.add_argument("--today", help="issue date YYYY-MM-DD (default: today)")
    e = sub.add_parser("explain", help="explain a saved quote from its trace")
    e.add_argument("quote_id")
    e.add_argument("--version", type=int)
    args = parser.parse_args(argv)
    return cmd_price(args) if args.command == "price" else cmd_explain(args)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main())
