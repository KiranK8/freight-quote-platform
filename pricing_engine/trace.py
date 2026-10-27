"""The calculation trace: what every step used and produced, in JSON.

A trace has the engine version, the request, the snapshot rows the request can use
(reference.subset_for), the issue date, and one entry per step (and option) with its
inputs, the ids of the rows it used and its result. It is stored in quote.quote.calc_trace;
engine.recompute(trace) prices the request again from it, and explain() turns it into
plain sentences (CLI "explain <quote_id>").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from pricing_engine.reference import _encode


def jsonable(value: Any) -> Any:
    """Decimals as text (exact), dates ISO, models and dataclasses as dicts."""
    if isinstance(value, BaseModel):
        return jsonable(value.model_dump())
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [jsonable(v) for v in value]
    if isinstance(value, Decimal | date):
        return _encode(value)
    if hasattr(value, "__dataclass_fields__"):
        return _encode(value)
    return value


@dataclass
class Trace:
    steps: list[dict[str, Any]] = field(default_factory=list)

    def add(self, step: int, name: str, option: str | None = None, **data: Any) -> None:
        entry: dict[str, Any] = {"step": step, "name": name}
        if option:
            entry["option"] = option
        entry.update(jsonable(data))
        self.steps.append(entry)


def _fmt(v: Any) -> str:
    return "-" if v is None else str(v)


def _kg(v: Any) -> str:
    return f"{Decimal(v):.1f}"


def explain(trace: dict[str, Any], option: str | None = None) -> list[str]:
    """Plain-language explanation of a trace (one option, or all)."""
    out = [
        f"Engine {trace.get('engine_version')}, price date {trace.get('price_date')}, "
        f"issued {trace.get('today')}."
    ]
    for s in trace.get("steps", []):
        if option and s.get("option") not in (None, option):
            continue
        n, name = s["step"], s["name"]
        tag = f" [{s['option']}]" if s.get("option") else ""
        if name == "measures":
            out.append(
                f"Step 3{tag}: volume {s['volume_m3']} m3 ({_kg(s['volume_kg'])} kg), "
                f"{s['ldm']} ldm ({_kg(s['ldm_kg'])} kg), actual {s['actual_kg']} kg -> "
                f"chargeable {s['chargeable_kg']} kg (highest, whole kg"
                + (", groupage rounded up" if s["chargeable_kg"] != s["raw_chargeable_kg"] else "")
                + ")."
            )
        elif name == "service_type":
            out.append(
                f"Step 4{tag}: service type {s['service_type']}"
                + (f", vehicle {s['vehicle']}" if s.get("vehicle") else "")
                + "."
            )
        elif name == "location":
            out.append(
                f"Step 5{tag}: {s['from_plz']} -> {s['to_plz']}: {s['road_km']} road km, zone "
                f"{s['zone']} ({s['zone_method']}), island ends {s['island_ends']}; "
                f"review: {', '.join(s['review']) or 'none'}."
            )
        elif name == "price_list":
            out.append(
                f"Step 6{tag}: customer {_fmt(s['customer_no'])}, contract "
                f"{_fmt(s['contract_id'])}, price list {_fmt(s['tariff_id'])} ({_fmt(s['level'])})."
            )
        elif name == "base_freight":
            line = s.get("line") or {}
            out.append(
                f"Step 7{tag}: base freight {_fmt(line.get('amount'))} = {_fmt(line.get('rate'))}"
                f" x {_fmt(line.get('quantity'))} {line.get('unit', '')} "
                f"(source {_fmt(line.get('source_tariff_line_id') or line.get('source_rule_id'))}"
                f", {s['price_source']})."
            )
        elif name == "discount":
            out.append(
                f"Step 8{tag}: discount {s['discount']}, minimum top-up "
                f"{_fmt(s.get('minimum_top_up'))} -> net base {s['net_base']}."
            )
        elif name == "toll":
            line = s.get("line")
            out.append(
                f"Step 11{tag}: toll {s['mode']}: "
                + (f"{line['amount']}." if line else "included, no line.")
            )
        elif name == "lines":
            out.append(f"Step 9{tag}: surcharges added; price lines of the quote:")
            for line in s["lines"]:
                out.append(
                    f"  {line['charge_code']}: {line['amount']} ({line['description']}; "
                    f"{line['rate']} x {line['quantity']} {line['unit']}; source "
                    f"{_fmt(line.get('source_rule_id') or line.get('source_tariff_line_id'))})"
                )
        elif name == "diesel":
            out.append(f"Step 10{tag}: diesel {s['pct']} % ({s['source']}).")
        elif name == "totals":
            out.append(f"Step 12{tag}: net {s['net']}, VAT {s['vat']}, gross {s['gross']}.")
        elif name == "cost":
            parts = ", ".join(f"{c['code']} {c['amount']}" for c in s.get("lines", []))
            out.append(f"Step 13{tag}: cost {_fmt(s['total'])} ({s.get('sub_id')}: {parts}).")
        elif name == "margin":
            out.append(f"Step 14{tag}: margin {_fmt(s['margin_display'])} %.")
        elif name == "history":
            out.append(
                f"Step 15{tag}: {s['verdict']}"
                + (
                    f": {s['value_display']} per unit vs p10 {s['p10']} / median "
                    f"{s['median']} / p90 {s['p90']} (n {s['n']}, {s['scope']}, "
                    f"{s['compared']})"
                    if s.get("scope")
                    else ""
                )
                + "."
            )
        elif name == "decision":
            reasons = "; ".join(f"{r['code']}: {r['message']}" for r in s["reasons"])
            out.append(
                f"Step 16{tag}: {s['status']}"
                + (f" because {reasons}" if reasons else " (all checks passed)")
                + "."
            )
        elif name == "unpriced":
            reasons = "; ".join(f"{r['code']}: {r['message']}" for r in s["reasons"])
            out.append(f"Step {n}: not priced: {reasons}.")
        elif name == "validation":
            out.append(f"Step 1: {len(s['errors'])} input error(s).")
    return out
