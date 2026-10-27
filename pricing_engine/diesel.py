"""Step 10: diesel surcharge.

docs/pricing_rules.md, step 10. Contract FIXED: the contract's %. Otherwise the floater:
diesel index of the month before the price date, band price_from <= index < price_to.
A month not published yet -> the latest published month and warning DIESEL_PROVISIONAL.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from pricing_engine.models import EngineMessage, PriceLine
from pricing_engine.reference import Contract, MissingReference, ReferenceSnapshot
from pricing_engine.rounding import fmt_number, percent_of


@dataclass(frozen=True)
class DieselRate:
    pct: Decimal
    source: str
    month: date | None = None
    index: Decimal | None = None
    warning: EngineMessage | None = None


def previous_month(day: date) -> date:
    return (day.replace(day=1) - timedelta(days=1)).replace(day=1)


def floater(snap: ReferenceSnapshot) -> DieselRate:
    """Floater % from the index of the month before the price date."""
    wanted = previous_month(snap.price_date)
    published = [d for d in snap.diesel_index if d.month <= wanted]
    if not published:
        raise MissingReference("diesel_index", f"no month up to {wanted:%Y-%m} published")
    row = max(published, key=lambda d: d.month)
    warning = None
    if row.month != wanted:
        warning = EngineMessage(
            code="DIESEL_PROVISIONAL",
            message=f"diesel index {wanted:%Y-%m} is not published yet; "
            f"{row.month:%Y-%m} ({row.price}) used provisionally",
            step=10,
        )
    for band in snap.floater_bands:
        if band.price_from <= row.price < band.price_to:
            return DieselRate(
                band.surcharge_pct,
                f"FLOATER {row.month:%Y-%m} {row.price} -> {band.price_from}-{band.price_to}",
                row.month,
                row.price,
                warning,
            )
    raise MissingReference("diesel_floater_band", f"no band contains {row.price}")


def rate_for(snap: ReferenceSnapshot, contract: Contract | None) -> DieselRate:
    if contract is not None and contract.diesel_mode == "FIXED":
        return DieselRate(contract.diesel_fixed_pct, contract.contract_id)  # type: ignore[arg-type]
    return floater(snap)


def line(snap: ReferenceSnapshot, net_base: Decimal, rate: DieselRate) -> PriceLine:
    return PriceLine(
        charge_code="DIESEL",
        description=f"{snap.charge_type('DIESEL').name_en} {fmt_number(rate.pct)} %",
        basis="PERCENT",
        rate=rate.pct,
        quantity=net_base,
        unit="EUR",
        amount=percent_of(net_base, rate.pct),
        source_rule_id=rate.source,
    )
