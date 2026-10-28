"""Step 15: compare the price with past shipments of the same lane and size band.

docs/pricing_rules.md, step 15. The customer's own row (scope CUSTOMER) compares the net
base after discount with p10 / p90; without it the row of all customers (scope ALL)
compares the standard-list equivalent of the base with the band list_p10 / list_p90 of
standard-list equivalents (decision 90): base before discount x standard list price / price
of the list used, same zone and weight bracket on the price date (factor 1 for part loads,
full trucks and the standard list itself).
Measure: per 100 kg chargeable (GROUPAGE, PART_LOAD) or per road km (FTL).
"""

from __future__ import annotations

from decimal import Decimal

from pricing_engine.base import bracket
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


def standard_equivalent(
    snap: ReferenceSnapshot, tariff_id: str | None, zone: int | None, kg: int, amount: Decimal
) -> Decimal | None:
    """The base before discount in standard-list terms (unrounded, decision 90).

    tariff_id None (part load, full truck, history fallback) or the standard list itself:
    the amount as it is. None when the standard list or the list used has no price for the
    zone and bracket (no fair comparison possible).
    """
    standard = next((t for t in snap.tariffs if t.owner == "STANDARD"), None)
    if tariff_id is None or (standard is not None and standard.tariff_id == tariff_id):
        return amount
    if standard is None or zone is None:
        return None
    used = bracket(snap, tariff_id, zone, kg)
    std = bracket(snap, standard.tariff_id, zone, kg)
    if used is None or std is None or not used.price or std.price is None or used.unit != std.unit:
        return None
    return amount * std.price / used.price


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
    standard_base: Decimal | None,
    net_base: Decimal,
) -> HistoryResult:
    """standard_base: the base before discount in standard-list terms (standard_equivalent)."""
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
        if standard_base is None or row.list_p10 is None or row.list_p90 is None:
            return HistoryResult(verdict="NO_HISTORY", band_code=band.band_code)
        compared, amount = "STANDARD_EQUIVALENT", standard_base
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
