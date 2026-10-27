"""Step 15: compare the price with past shipments of the same lane and size band.

docs/pricing_rules.md, step 15. The customer's own row (scope CUSTOMER) compares the net
base after discount with p10 / p90; without it the row of all customers (scope ALL)
compares the base before discount with the list-equivalent band list_p10 / list_p90.
Measure: per 100 kg chargeable (GROUPAGE, PART_LOAD) or per road km (FTL).
"""

from __future__ import annotations

from decimal import Decimal

from pricing_engine.models import HistoryResult
from pricing_engine.reference import HistoryBand, LaneHistory, ReferenceSnapshot
from pricing_engine.rounding import HUNDRED
from pricing_engine.service_type import PER_SHIPMENT_MAX_KG


def band_for(
    snap: ReferenceSnapshot, service_type: str, chargeable_kg: int, ldm: Decimal
) -> HistoryBand | None:
    """Band (from, to]: chargeable kg for groupage, loading metres otherwise."""
    for b in snap.history_bands:
        if b.service_type != service_type:
            continue
        value = Decimal(chargeable_kg) if b.measure == "KG" else ldm
        if value > b.from_value and (b.to_value is None or value <= b.to_value):
            return b
    return None


def lane_row(
    snap: ReferenceSnapshot,
    customer_no: str | None,
    from_plz: str,
    to_plz: str,
    service_type: str,
    band_code: str,
) -> LaneHistory | None:
    """The customer's own row if published, else the row of all customers."""
    rows = [
        h
        for h in snap.lane_history
        if (h.from_plz2, h.to_plz2, h.service_type, h.band_code)
        == (from_plz[:2], to_plz[:2], service_type, band_code)
    ]
    own = [
        h for h in rows if h.scope == "CUSTOMER" and h.customer_no == customer_no and customer_no
    ]
    if own:
        return own[0]
    return next((h for h in rows if h.scope == "ALL"), None)


def per_unit(amount: Decimal, service_type: str, chargeable_kg: int, road_km: int) -> Decimal:
    """Amount per 100 kg chargeable, or per road km for FTL (unrounded)."""
    if service_type == "FTL":
        return amount / Decimal(road_km)
    return amount / (Decimal(chargeable_kg) / HUNDRED)


def check(
    snap: ReferenceSnapshot,
    *,
    customer_no: str | None,
    from_plz: str,
    to_plz: str,
    service_type: str,
    chargeable_kg: int,
    ldm: Decimal,
    road_km: int,
    base_before_discount: Decimal,
    net_base: Decimal,
) -> HistoryResult:
    if service_type == "GROUPAGE" and chargeable_kg <= PER_SHIPMENT_MAX_KG:
        return HistoryResult(verdict="NO_HISTORY")
    band = band_for(snap, service_type, chargeable_kg, ldm)
    if band is None:
        return HistoryResult(verdict="NO_HISTORY")
    row = lane_row(snap, customer_no, from_plz, to_plz, service_type, band.band_code)
    if row is None:
        return HistoryResult(verdict="NO_HISTORY", band_code=band.band_code)
    if row.scope == "CUSTOMER":
        compared, amount, p10, median, p90 = "NET_BASE", net_base, row.p10, row.median, row.p90
    else:
        compared, amount = "LIST_BASE", base_before_discount
        p10, median, p90 = row.list_p10, row.list_median, row.list_p90
    value = per_unit(amount, service_type, chargeable_kg, road_km)
    verdict = "BELOW" if value < p10 else "ABOVE" if value > p90 else "WITHIN"
    return HistoryResult(
        verdict=verdict,
        scope=row.scope,  # type: ignore[arg-type]
        compared=compared,  # type: ignore[arg-type]
        band_code=band.band_code,
        measure=row.measure,
        value=value,
        n=row.n,
        p10=p10,
        median=median,
        p90=p90,
    )
