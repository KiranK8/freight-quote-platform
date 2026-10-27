"""Step 8: discount and minimum charge.

docs/pricing_rules.md, step 8. Discount = base x contract % (own negative line);
net base = max(base - discount, minimum charge of the price list); a MIN_CHARGE line tops
up the difference (decision 72: the minimum applies after the discount).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from pricing_engine.models import PriceLine
from pricing_engine.reference import Contract, ReferenceSnapshot
from pricing_engine.rounding import ZERO, fmt_number, money, percent_of


@dataclass(frozen=True)
class NetBase:
    discount_line: PriceLine | None
    minimum_line: PriceLine | None
    discount: Decimal  # positive amount
    net_base: Decimal


def apply(
    snap: ReferenceSnapshot,
    base: Decimal,
    contract: Contract | None,
    minimum_charge: Decimal | None,
) -> NetBase:
    pct = contract.discount_pct if contract else Decimal(0)
    discount = percent_of(base, pct) if pct > 0 else ZERO
    discount_line = None
    if discount > 0:
        discount_line = PriceLine(
            charge_code="DISCOUNT",
            description=f"{snap.charge_type('DISCOUNT').name_en} {fmt_number(pct)} % (contract)",
            basis="PERCENT",
            rate=pct,
            quantity=base,
            unit="EUR",
            amount=-discount,
            source_rule_id=contract.contract_id if contract else None,
        )
    net = money(base - discount)
    minimum_line = None
    if minimum_charge is not None and net < minimum_charge:
        top_up = money(minimum_charge - net)
        minimum_line = PriceLine(
            charge_code="MIN_CHARGE",
            description=f"{snap.charge_type('MIN_CHARGE').name_en} {minimum_charge} (top-up)",
            basis="FLAT",
            rate=top_up,
            quantity=Decimal(1),
            unit="shipment",
            amount=top_up,
        )
        net = money(minimum_charge)
    return NetBase(discount_line, minimum_line, discount, net)
