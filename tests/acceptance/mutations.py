"""Mutation check: break one rule at a time and show which acceptance cases notice.

Each mutation changes the pricing snapshot of every case (EngineDriver(adjust=...), a
test-only hook) or patches one function; the database and the code stay unchanged. A
mutation is "caught" when at least one case fails. A test set that never fails proves
nothing.

Usage (venv active, database running):
    python -m tests.acceptance.mutations            print the table
    python -m tests.acceptance.mutations --report   also write docs/reports/phase-08-mutations.md
"""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from unittest import mock

from pricing_engine import tariff
from pricing_engine.reference import Contract, ReferenceSnapshot
from tests.acceptance import runner

REPORT = Path(__file__).resolve().parents[2] / "docs" / "reports" / "phase-08-mutations.md"


def diesel_12(snap: ReferenceSnapshot) -> ReferenceSnapshot:
    bands = tuple(
        replace(b, surcharge_pct=Decimal("12.00")) if b.surcharge_pct == Decimal("11.50") else b
        for b in snap.floater_bands
    )
    return replace(snap, floater_bands=bands)


def cbm_300(snap: ReferenceSnapshot) -> ReferenceSnapshot:
    rules = tuple(
        replace(r, value=Decimal(300)) if r.code == "CBM_TO_KG" else r for r in snap.rules
    )
    return replace(snap, rules=rules)


def margin_floor_25(snap: ReferenceSnapshot) -> ReferenceSnapshot:
    policies = tuple(
        replace(m, min_margin_pct=Decimal(25)) if m.service_type == "GROUPAGE" else m
        for m in snap.margin_policies
    )
    return replace(snap, margin_policies=policies)


def no_island_surcharge(snap: ReferenceSnapshot) -> ReferenceSnapshot:
    geography = tuple(
        replace(
            g,
            start=g.start and replace(g.start, island_surcharge=False),
            end=g.end and replace(g.end, island_surcharge=False),
        )
        for g in snap.geography
    )
    return replace(snap, geography=geography)


@contextlib.contextmanager
def guest_discount():
    """Guests get the contract terms of a customer with 8 % discount."""
    original = tariff.contract_for

    def patched(snap, customer_no):
        found = original(snap, customer_no)
        if customer_no is None:
            return Contract(
                "MUTATION",
                "GUEST",
                snap.price_date,
                None,
                "STD",
                Decimal("8.00"),
                "FLOATER",
                None,
                "PERCENT",
                Decimal("9.5"),
                "OK",
            )
        return found

    with mock.patch.object(tariff, "contract_for", patched):
        yield


@dataclass(frozen=True)
class Mutation:
    name: str
    adjust: Callable | None = None
    patch: Callable | None = None


MUTATIONS = [
    Mutation("Diesel band 1.600-1.650: 11.5 % -> 12 %", adjust=diesel_12),
    Mutation("CBM_TO_KG 250 -> 300 kg per m3", adjust=cbm_300),
    Mutation("Margin floor GROUPAGE 12 % -> 25 %", adjust=margin_floor_25),
    Mutation("Island surcharge removed", adjust=no_island_surcharge),
    Mutation("Guest gets an 8 % discount", patch=guest_discount),
]


def run_mutation(m: Mutation) -> list[str]:
    """Ids of the cases that fail under the mutation."""
    ids = {c["id"] for c in runner.load_cases()["cases"]}
    driver = runner.EngineDriver(adjust=m.adjust)
    with m.patch() if m.patch else contextlib.nullcontext():
        result = runner.run_all(driver, only=ids)
    return sorted(r.case_id for r in result.cases if not r.passed)


def table(results: dict[str, list[str]]) -> str:
    lines = ["| Mutation | Cases that fail | Caught |", "|---|---|---|"]
    for name, failed in results.items():
        lines.append(
            f"| {name} | {', '.join(failed) or '-'} ({len(failed)}) | "
            f"{'yes' if failed else '**no**'} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    results = {m.name: run_mutation(m) for m in MUTATIONS}
    text = table(results)
    print(text)
    if "--report" in args:
        REPORT.write_bytes(
            (
                "# Phase 8 mutation check\n\n"
                "Written by `python -m tests.acceptance.mutations --report`. "
                "One rule is broken at a\n"
                "time in the pricing snapshot of every case (test-only hook) or by patching one\n"
                "function; a mutation is caught when at least one acceptance case fails.\n\n"
                + text
                + "\n"
            ).encode("utf-8")
        )
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
