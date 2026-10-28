"""Step 7: base freight from the price list, or from the price history as a fallback.

docs/pricing_rules.md, step 7.
  GROUPAGE  PER_100KG: chargeable kg / 100 x price of the bracket kg_from < kg <= kg_to
            PER_SHIPMENT (up to 100 kg): the bracket price
            break weight (BREAK_WEIGHT_ENABLED): the next bracket's first weight if cheaper
  PART_LOAD ldm x price per ldm of the km band
  FTL       max(road km x price per km of the vehicle and km band, minimum price)
  fallback  list median of the lane band x chargeable kg / 100 (or x road km for FTL)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from pricing_engine.models import EngineMessage, PriceLine
from pricing_engine.reference import LaneHistory, ReferenceSnapshot, Tariff, TariffLine
from pricing_engine.rounding import HUNDRED, money


@dataclass(frozen=True)
class BaseFreight:
    line: PriceLine | None  # None: no price
    price_source: str = "TARIFF"
    tariff_id: str | None = None
    minimum_charge: Decimal | None = None  # price list minimum (groupage), applied in step 8
    reasons: tuple[EngineMessage, ...] = ()  # review reasons (ON_REQUEST_PRICE, ...)
    warnings: tuple[EngineMessage, ...] = ()
    detail: dict = field(default_factory=dict)

    @property
    def amount(self) -> Decimal:
        return self.line.amount if self.line else Decimal(0)


def in_km_band(km_from: int, km_to: int | None, km: int) -> bool:
    """Bands cover over km_from up to and including km_to; 0 km belongs to the first band."""
    return (km_from < km or (km_from == 0 and km == 0)) and (km_to is None or km <= km_to)


def _name(snap: ReferenceSnapshot) -> str:
    return snap.charge_type("BASE_FREIGHT").name_en


def bracket(snap: ReferenceSnapshot, tariff_id: str, zone: int, kg: int) -> TariffLine | None:
    for line in snap.tariff_lines:
        if line.tariff_id == tariff_id and line.zone == zone and line.kg_from < kg <= line.kg_to:
            return line
    return None


def groupage_base(snap: ReferenceSnapshot, tariff: Tariff, zone: int, kg: int) -> BaseFreight:
    line = bracket(snap, tariff.tariff_id, zone, kg)
    if line is None:
        return BaseFreight(
            None,
            tariff_id=tariff.tariff_id,
            reasons=(
                EngineMessage(
                    code="REFERENCE_DATA_MISSING",
                    message=f"{tariff.tariff_id} has no line for zone {zone}, {kg} kg",
                    step=7,
                ),
            ),
        )
    if line.on_request or line.price is None:
        return BaseFreight(
            None,
            tariff_id=tariff.tariff_id,
            reasons=(
                EngineMessage(
                    code="ON_REQUEST_PRICE",
                    message=f"{tariff.tariff_id}: zone {zone}, {line.kg_from}-{line.kg_to} kg "
                    "is priced on request",
                    step=7,
                ),
            ),
            detail={"tariff_line_id": line.tariff_line_id},
        )
    # the bracket as the price list names it: kg_from < kg <= kg_to -> "2,001-2,500 kg"
    where = f"zone {zone}, {line.kg_from + 1:,}-{line.kg_to:,} kg"
    if line.unit == "PER_SHIPMENT":
        price_line = PriceLine(
            charge_code="BASE_FREIGHT",
            description=f"{_name(snap)} ({where}, per shipment)",
            basis="FLAT",
            rate=line.price,
            quantity=Decimal(1),
            unit="shipment",
            amount=money(line.price),
            source_tariff_line_id=line.tariff_line_id,
        )
        return BaseFreight(
            price_line, tariff_id=tariff.tariff_id, minimum_charge=tariff.minimum_charge
        )
    units = Decimal(kg) / HUNDRED
    amount = money(line.price * units)
    price_line = PriceLine(
        charge_code="BASE_FREIGHT",
        description=f"{_name(snap)} ({where})",
        basis="PER_100KG",
        rate=line.price,
        quantity=units,
        unit="100 kg",
        amount=amount,
        source_tariff_line_id=line.tariff_line_id,
    )
    warnings: tuple[EngineMessage, ...] = ()
    detail: dict = {"tariff_line_id": line.tariff_line_id, "price": line.price, "kg": kg}
    if snap.rule("BREAK_WEIGHT_ENABLED") == 1:
        break_line, detail_bw = _break_weight(snap, tariff, zone, line, amount)
        detail["break_weight"] = detail_bw
        if break_line is not None:
            price_line = break_line
            warnings = (
                EngineMessage(
                    code="BREAK_WEIGHT_APPLIED",
                    message=f"charged as {break_line.quantity * HUNDRED} kg at "
                    f"{break_line.rate} (cheaper than {amount})",
                    step=7,
                ),
            )
    return BaseFreight(
        price_line,
        tariff_id=tariff.tariff_id,
        minimum_charge=tariff.minimum_charge,
        warnings=warnings,
        detail=detail,
    )


def _break_weight(
    snap: ReferenceSnapshot, tariff: Tariff, zone: int, line: TariffLine, amount: Decimal
) -> tuple[PriceLine | None, dict]:
    """The first chargeable weight of the next bracket, if that costs less."""
    bw_kg = line.kg_to + int(snap.rule("GROUPAGE_ROUND_KG"))
    nxt = bracket(snap, tariff.tariff_id, zone, bw_kg)
    if nxt is None or nxt.on_request or nxt.price is None or nxt.unit != "PER_100KG":
        return None, {"checked_kg": bw_kg, "result": "no next bracket"}
    units = Decimal(bw_kg) / HUNDRED
    bw_amount = money(nxt.price * units)
    info = {"checked_kg": bw_kg, "price": nxt.price, "amount": bw_amount, "normal": amount}
    if bw_amount >= amount:
        return None, info
    return (
        PriceLine(
            charge_code="BASE_FREIGHT",
            description=f"{_name(snap)} (zone {zone}, break weight {bw_kg:,} kg)",
            basis="PER_100KG",
            rate=nxt.price,
            quantity=units,
            unit="100 kg",
            amount=bw_amount,
            source_tariff_line_id=nxt.tariff_line_id,
        ),
        info,
    )


def part_load_base(snap: ReferenceSnapshot, km: int, ldm: Decimal) -> BaseFreight:
    rate = next((r for r in snap.part_load_rates if in_km_band(r.km_from, r.km_to, km)), None)
    if rate is None:
        return BaseFreight(None)
    band = f"{rate.km_from}-{rate.km_to or 'open'} km"
    year = rate.valid_from.year
    return BaseFreight(
        PriceLine(
            charge_code="BASE_FREIGHT",
            description=f"{_name(snap)} (part load, {band})",
            basis="PER_LDM",
            rate=rate.price_per_ldm,
            quantity=ldm,
            unit="ldm",
            amount=money(rate.price_per_ldm * ldm),
            source_tariff_line_id=f"PART_LOAD-{rate.valid_from:%Y%m%d}/{rate.km_from}",
        ),
        tariff_id=f"PART_LOAD-{year}",
    )


def ftl_base(snap: ReferenceSnapshot, km: int, vehicle: str) -> BaseFreight:
    rate = next(
        (r for r in snap.ftl_rates if r.vehicle == vehicle and in_km_band(r.km_from, r.km_to, km)),
        None,
    )
    if rate is None:
        return BaseFreight(None)
    source = f"FTL-{rate.valid_from:%Y%m%d}/{vehicle}/{rate.km_from}"
    by_km = money(rate.price_per_km * km)
    if by_km >= rate.min_price:
        line = PriceLine(
            charge_code="BASE_FREIGHT",
            description=f"{_name(snap)} (full truck {vehicle}, {km} km)",
            basis="PER_KM",
            rate=rate.price_per_km,
            quantity=Decimal(km),
            unit="km",
            amount=by_km,
            source_tariff_line_id=source,
        )
    else:
        line = PriceLine(
            charge_code="BASE_FREIGHT",
            description=f"{_name(snap)} (full truck {vehicle}, minimum price)",
            basis="FLAT",
            rate=rate.min_price,
            quantity=Decimal(1),
            unit="truck",
            amount=money(rate.min_price),
            source_tariff_line_id=source,
        )
    return BaseFreight(line, tariff_id=f"FTL-{rate.valid_from.year}")


def history_fallback(
    snap: ReferenceSnapshot,
    row: LaneHistory | None,
    service_type: str,
    kg: int,
    km: int,
    reasons: tuple[EngineMessage, ...],
) -> BaseFreight:
    """No price from a price list: base = list median of the lane band x quantity."""
    if row is None:
        return BaseFreight(None, reasons=reasons)
    if service_type == "FTL":
        quantity, unit, basis = Decimal(km), "km", "PER_KM"
    else:
        quantity, unit, basis = Decimal(kg) / HUNDRED, "100 kg", "PER_100KG"
    who = row.customer_no or "ALL"
    source = f"HISTORY/{row.scope}/{who}/{row.from_plz2}-{row.to_plz2}/{row.band_code}"
    line = PriceLine(
        charge_code="BASE_FREIGHT",
        description=f"{_name(snap)} (from price history, median {row.list_median} per {unit})",
        basis=basis,  # type: ignore[arg-type]
        rate=row.list_median,
        quantity=quantity,
        unit=unit,
        amount=money(row.list_median * quantity),
        source_rule_id=source,
    )
    fallback = EngineMessage(
        code="HISTORY_FALLBACK",
        message=f"no price list price; base freight from the price history ({row.scope}, "
        f"n = {row.n}, median {row.list_median})",
        step=7,
    )
    return BaseFreight(line, price_source="HISTORY_FALLBACK", reasons=reasons + (fallback,))
