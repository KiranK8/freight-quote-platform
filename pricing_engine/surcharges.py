"""Step 9: surcharges for options, service level and conditions.

docs/pricing_rules.md, step 9. Each trigger names a charge code; the amount comes from
the rule in ref.surcharge_rule valid on the price date, by its calc_method, then clipped
to min_amount / max_amount. Adding a new surcharge type: add the charge code to the
charge_type seed and the price files, and its trigger in triggers() below.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from pricing_engine.models import EngineMessage, Measures, PriceLine, QuoteRequest
from pricing_engine.reference import MissingReference, ReferenceSnapshot, SurchargeRule
from pricing_engine.rounding import HUNDRED, money


@dataclass(frozen=True)
class Trigger:
    charge_code: str
    count: int = 1  # PER_SHIPMENT: how often (island ends); PER_UNIT: units
    why: str = ""


def triggers(
    request: QuoteRequest,
    service_level_charge: str | None,
    m: Measures,
    island_ends: int,
) -> list[Trigger]:
    """Which charges the request triggers, in a fixed order."""
    out: list[Trigger] = []
    if service_level_charge:
        out.append(Trigger(service_level_charge, why="service level"))
    acc = request.accessorials
    if acc.avis:
        out.append(Trigger("AVIS", why="Avis requested"))
    if acc.tail_lift_pickup:
        out.append(Trigger("TAIL_LIFT_PICKUP", why="tail lift at pickup"))
    if acc.tail_lift_delivery:
        out.append(Trigger("TAIL_LIFT_DELIVERY", why="tail lift at delivery"))
    if acc.pallet_exchange and m.pallets > 0:
        out.append(Trigger("PALLET_EXCHANGE", m.pallets, why=f"{m.pallets} pallets exchanged"))
    if request.is_adr:
        out.append(Trigger("ADR", why="dangerous goods"))
    if island_ends:
        out.append(Trigger("ISLAND", island_ends, why=f"{island_ends} island end(s)"))
    if request.insurance:
        out.append(Trigger("INSURANCE", why="insurance requested"))
    return out


def _clip(amount: Decimal, rule: SurchargeRule) -> tuple[Decimal, str | None]:
    if rule.min_amount is not None and amount < rule.min_amount:
        return money(rule.min_amount), "minimum"
    if rule.max_amount is not None and amount > rule.max_amount:
        return money(rule.max_amount), "maximum"
    return amount, None


def surcharge_line(
    rule: SurchargeRule,
    trigger: Trigger,
    name: str,
    *,
    m: Measures,
    net_base: Decimal,
    road_km: int,
    goods_value: Decimal | None,
) -> PriceLine | None:
    """Amount of one surcharge by its calc_method (None: never quoted, e.g. waiting time)."""
    method, value = rule.calc_method, rule.value
    if method == "PER_SHIPMENT":
        basis, rate, qty, unit = "FLAT", value, Decimal(trigger.count), "shipment"
        if trigger.count > 1:
            unit = "end"
        amount = money(value * qty)
    elif method == "PER_UNIT":
        basis, rate, qty, unit = "PER_PALLET", value, Decimal(trigger.count), "pallet"
        amount = money(value * qty)
    elif method == "PER_100KG":
        basis, rate, qty, unit = "PER_100KG", value, Decimal(m.chargeable_kg) / HUNDRED, "100 kg"
        amount = money(value * qty)
    elif method == "PER_KM":
        basis, rate, qty, unit = "PER_KM", value, Decimal(road_km), "km"
        amount = money(value * qty)
    elif method == "PERCENT_OF_BASE":
        basis, rate, qty, unit = "PERCENT", value, net_base, "EUR"
        amount = money(net_base * value / HUNDRED)
    elif method == "PERCENT_OF_GOODS_VALUE":
        if goods_value is None:
            return None
        basis, rate, qty, unit = "PERCENT", value, goods_value, "EUR goods value"
        amount = money(goods_value * value / HUNDRED)
    elif method == "PER_HOUR":
        return None
    else:
        raise MissingReference(rule.surcharge_id, f"unknown calc_method {method}")
    clipped, limit = _clip(amount, rule)
    description = name
    if limit:
        basis, rate, qty, unit = "FLAT", clipped, Decimal(1), "shipment"
        description = f"{name} ({limit} {clipped})"
    return PriceLine(
        charge_code=trigger.charge_code,
        description=description,
        basis=basis,  # type: ignore[arg-type]
        rate=rate,
        quantity=qty,
        unit=unit,
        amount=clipped,
        source_rule_id=rule.surcharge_id,
    )


def price(
    snap: ReferenceSnapshot,
    found: list[Trigger],
    *,
    m: Measures,
    net_base: Decimal,
    road_km: int,
    goods_value: Decimal | None,
) -> tuple[list[PriceLine], list[EngineMessage]]:
    lines: list[PriceLine] = []
    reasons: list[EngineMessage] = []
    for t in found:
        try:
            rule = snap.surcharge(t.charge_code)
            name = snap.charge_type(t.charge_code).name_en
        except MissingReference as exc:
            reasons.append(EngineMessage(code="REFERENCE_DATA_MISSING", message=str(exc), step=9))
            continue
        line = surcharge_line(
            rule, t, name, m=m, net_base=net_base, road_km=road_km, goods_value=goods_value
        )
        if line is not None:
            lines.append(line)
    return lines, reasons
