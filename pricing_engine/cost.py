"""Step 13: estimated cost (subcontractor rates, diesel and toll on cost, cost extras).

docs/pricing_rules.md, step 13 (decision 49).
  subcontractor  the one whose areas contain the first digit of the delivery postcode
  GROUPAGE       ref.cost_rate of subcontractor, zone, weight bracket
  FTL            ref.cost_rate FTL of the vehicle and km band x road km
  PART_LOAD      40t cost per km x road km x ldm / TRUCK_LDM x PART_LOAD_COST_FACTOR
  diesel / toll  cost freight x floater % / x catalogue TOLL %
  extras         ref.cost_extra for the same triggers as the surcharges (not express/fixed)
"""

from __future__ import annotations

from decimal import Decimal

from pricing_engine.base import in_km_band
from pricing_engine.models import CostLine, CostResult, EngineMessage, Measures
from pricing_engine.reference import MissingReference, ReferenceSnapshot
from pricing_engine.rounding import HUNDRED, money, percent_of
from pricing_engine.surcharges import Trigger

NO_COST_EXTRA = {"EXPRESS", "FIXED_DAY", "FIXED_TIME"}


def subcontractor_for(snap: ReferenceSnapshot, to_plz: str) -> str:
    for sub in snap.subcontractors:
        if to_plz[0] in sub.areas:
            return sub.sub_id
    raise MissingReference("subcontractor", f"no subcontractor serves area {to_plz[0]}")


def freight_cost(
    snap: ReferenceSnapshot,
    service_type: str,
    sub_id: str,
    zone: int,
    m: Measures,
    road_km: int,
    vehicle: str | None,
) -> CostLine:
    if service_type == "GROUPAGE":
        kg = m.chargeable_kg
        for c in snap.cost_rates:
            if (c.service_type, c.sub_id, c.zone) == ("GROUPAGE", sub_id, zone) and (
                c.kg_from < kg <= c.kg_to  # type: ignore[operator]
            ):
                amount = c.cost if c.unit == "PER_SHIPMENT" else money(c.cost * kg / HUNDRED)
                return CostLine(
                    code="FREIGHT", amount=money(amount), source=f"COST/{sub_id}/{zone}/{c.kg_from}"
                )
        raise MissingReference("cost_rate", f"no groupage cost {sub_id} zone {zone} {kg} kg")
    use = vehicle if service_type == "FTL" and vehicle else "40t"
    rate = next(
        (
            c
            for c in snap.cost_rates
            if c.service_type == "FTL"
            and c.vehicle == use
            and in_km_band(c.km_from, c.km_to, road_km)  # type: ignore[arg-type]
        ),
        None,
    )
    if rate is None:
        raise MissingReference("cost_rate", f"no FTL cost {use} for {road_km} km")
    amount = money(rate.cost * road_km)
    source = f"COST/FTL/{use}/{rate.km_from}"
    if service_type == "PART_LOAD":
        factor = snap.rule("PART_LOAD_COST_FACTOR")
        amount = money(amount * m.ldm / snap.rule("TRUCK_LDM") * factor)
        source += f" x {m.ldm} ldm / {snap.rule('TRUCK_LDM')} x {factor}"
    return CostLine(code="FREIGHT", amount=amount, source=source)


def extra_cost(
    snap: ReferenceSnapshot, t: Trigger, m: Measures, road_km: int, goods_value: Decimal | None
) -> CostLine | None:
    if t.charge_code in NO_COST_EXTRA:
        return None
    row = snap.cost_extra(t.charge_code)
    method, value = row.calc_method, row.value
    if method == "PER_SHIPMENT":
        amount = value * t.count
    elif method == "PER_UNIT":
        amount = value * t.count
    elif method == "PER_100KG":
        amount = value * m.chargeable_kg / HUNDRED
    elif method == "PER_KM":
        amount = value * road_km
    elif method == "PERCENT_OF_GOODS_VALUE":
        if goods_value is None:
            return None
        amount = goods_value * value / HUNDRED
    else:
        raise MissingReference(f"cost_extra.{t.charge_code}", f"unknown calc_method {method}")
    return CostLine(
        code=t.charge_code,
        amount=money(amount),
        source=f"COST_EXTRA/{t.charge_code}/{row.valid_from:%Y%m%d}",
    )


def estimate(
    snap: ReferenceSnapshot,
    *,
    service_type: str,
    to_plz: str,
    zone: int,
    m: Measures,
    road_km: int,
    vehicle: str | None,
    floater_pct: Decimal | None,
    triggers: list[Trigger],
    goods_value: Decimal | None,
) -> tuple[CostResult, list[EngineMessage]]:
    """Cost lines and total; a missing row gives total None and REFERENCE_DATA_MISSING."""
    try:
        sub_id = subcontractor_for(snap, to_plz)
        freight = freight_cost(snap, service_type, sub_id, zone, m, road_km, vehicle)
        if floater_pct is None:
            raise MissingReference("diesel_index", "no floater % for the cost")
        toll_pct = snap.surcharge("TOLL").value
        lines = [
            freight,
            CostLine(
                code="DIESEL",
                amount=percent_of(freight.amount, floater_pct),
                source=f"floater {floater_pct} %",
            ),
            CostLine(
                code="TOLL",
                amount=percent_of(freight.amount, toll_pct),
                source=f"catalogue toll {toll_pct} %",
            ),
        ]
        for t in triggers:
            extra = extra_cost(snap, t, m, road_km, goods_value)
            if extra is not None:
                lines.append(extra)
    except MissingReference as exc:
        return CostResult(sub_id=None, lines=(), total=None), [
            EngineMessage(code="REFERENCE_DATA_MISSING", message=f"cost: {exc}", step=13)
        ]
    total = money(sum((x.amount for x in lines), Decimal(0)))
    return CostResult(sub_id=sub_id, lines=tuple(lines), total=total), []
