"""Steps 12 and 14: totals, VAT and margin.

docs/pricing_rules.md, steps 12 and 14. Lines are sorted by ref.charge_type.sort_order and
get the VAT rate if their charge type is vat_applicable. VAT is the sum of the
VAT-applicable lines x rate, rounded once per rate (per-line rounding would differ by a
cent: 94.65 instead of 94.64 in the example). Margin % = (net - cost) / net x 100,
unrounded.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from pricing_engine.models import PriceLine
from pricing_engine.reference import MissingReference, ReferenceSnapshot
from pricing_engine.rounding import HUNDRED, ZERO, money


def with_vat(snap: ReferenceSnapshot, lines: Sequence[PriceLine]) -> list[PriceLine]:
    """Sort the lines for the quote and set each line's VAT rate."""
    if snap.vat_rate is None:
        raise MissingReference("vat_rate", f"no VAT rate valid on {snap.price_date}")
    out = []
    for line in lines:
        rate = snap.vat_rate if snap.charge_type(line.charge_code).vat_applicable else Decimal(0)
        out.append(line.model_copy(update={"vat_rate": rate}))
    order = {c.charge_code: c.sort_order for c in snap.charge_types}
    return sorted(out, key=lambda x: order.get(x.charge_code, 999))


def totals(lines: Sequence[PriceLine]) -> tuple[Decimal, Decimal, Decimal]:
    """Net (sum of lines), VAT (rounded once per rate) and gross."""
    net = sum((x.amount for x in lines), ZERO)
    by_rate: dict[Decimal, Decimal] = {}
    for x in lines:
        if x.vat_rate:
            by_rate[x.vat_rate] = by_rate.get(x.vat_rate, ZERO) + x.amount
    vat = sum((money(base * rate / HUNDRED) for rate, base in sorted(by_rate.items())), ZERO)
    return money(net), money(vat), money(net + vat)


def margin_pct(net: Decimal, cost: Decimal | None) -> Decimal | None:
    """(net - cost) / net x 100, unrounded; None if the cost is unknown or net is 0."""
    if cost is None or net <= 0:
        return None
    return (net - cost) / net * HUNDRED
