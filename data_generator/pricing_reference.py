"""Independent reference pricer.

A deliberately simple, readable implementation of the pricing rules, written from the
project documents (docs/business_rules.md, docs/synthetic_data.md) and not from the
pricing engine. The generator prices the shipment history with it, and phase 7 tests the
real engine against it.

Steps (each a small function below):
 1. chargeable weight and service type
 2. contract and price list valid on the date (no valid version is an error, never a guess)
 3. base freight (groupage per shipment / per 100 kg with minimum, part load per ldm,
    FTL per km with minimum)
 4. discount; net freight = base freight - discount
 5. diesel (floater of the month before the ship date, or the contract's fixed %) and
    toll (contract % of net freight, included, or per km; no contract: catalogue %)
 6. extras from the surcharge catalogue (express % on the net freight), insurance
 7. cost (subcontractor of the delivery area, diesel and toll at the catalogue
    percentages, cost extras)
All amounts are Decimal, rounded half-up to cents at every step that produces an amount.

quote_rules=True (phase 8, acceptance tests) switches on the rules confirmed for quotes in
phase 7, written from docs/decisions.md and docs/pricing_rules.md, not from the engine:
minimum charge after the discount (decision 72), price list own -> group -> standard also
without a contract (decision 74), and a diesel month not yet published replaced by the
latest published month (pricing rules, step 10). Without it, the history is priced as in
phase 5.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from data_generator.common import money, round_to, version_year
from data_generator.model import (
    Contract,
    PriceBook,
    SurchargeRule,
    Tariff,
    valid_on,
)

HUNDRED = Decimal(100)


class PriceOnRequest(Exception):
    """The price list says "auf Anfrage" for this zone and weight."""


@dataclass(frozen=True)
class Request:
    ship_date: date
    customer_no: str | None
    from_plz: str
    to_plz: str
    zone: int
    road_km: int
    actual_kg: Decimal
    volume_m3: Decimal
    ldm: Decimal
    service_level: str = "STANDARD"
    pallets_exchanged: int = 0
    avis: bool = False
    tail_lift_pickup: bool = False
    tail_lift_delivery: bool = False
    adr: bool = False
    island: bool = False
    goods_value: Decimal | None = None  # insurance requested if set
    waiting_minutes: int = 0


@dataclass
class PriceResult:
    service_type: str
    chargeable_kg: int
    contract_id: str | None
    tariff_id: str
    tariff_base: Decimal  # base freight exactly as the price list gives it
    base_freight: Decimal  # base freight charged
    discount: Decimal
    net_freight: Decimal
    diesel_pct: Decimal
    diesel: Decimal
    toll: Decimal
    extras: dict[str, Decimal] = field(default_factory=dict)
    insurance: Decimal = Decimal("0.00")
    min_top_up: Decimal = Decimal("0.00")  # quote_rules: minimum charge after the discount
    diesel_month: date | None = None
    sub_id: str = ""
    cost_freight: Decimal = Decimal("0.00")
    cost_diesel: Decimal = Decimal("0.00")
    cost_toll: Decimal = Decimal("0.00")
    cost_extras: dict[str, Decimal] = field(default_factory=dict)

    @property
    def extras_total(self) -> Decimal:
        return sum(self.extras.values(), Decimal("0.00"))

    @property
    def net_total(self) -> Decimal:
        return self.net_freight + self.diesel + self.toll + self.extras_total + self.insurance

    @property
    def cost_total(self) -> Decimal:
        extras = sum(self.cost_extras.values(), Decimal("0.00"))
        return self.cost_freight + self.cost_diesel + self.cost_toll + extras

    @property
    def net_per_100kg(self) -> Decimal:
        return money(self.net_freight / (Decimal(self.chargeable_kg) / HUNDRED))

    @property
    def margin_pct(self) -> Decimal:
        return round_to((self.net_total - self.cost_total) / self.net_total * HUNDRED, 1)


# --- 1. weight and service type ----------------------------------------------------------


def raw_chargeable_kg(book: PriceBook, actual_kg: Decimal, volume_m3: Decimal, ldm: Decimal) -> int:
    weights = (
        actual_kg,
        volume_m3 * book.rules["CBM_TO_KG"],
        ldm * book.rules["LDM_TO_KG"],
    )
    return math.ceil(max(weights))


def service_type(book: PriceBook, kg: int, ldm: Decimal) -> str:
    for stype, max_kg, max_ldm, _ in book.service_rules:
        if kg <= max_kg and ldm <= max_ldm:
            return stype
    raise ValueError(f"shipment of {kg} kg / {ldm} ldm exceeds a full truck")


def chargeable_kg(book: PriceBook, stype: str, raw_kg: int) -> int:
    """Groupage over 100 kg is rounded up to GROUPAGE_ROUND_KG; up to 100 kg whole kg."""
    if stype == "GROUPAGE" and raw_kg > 100:
        step = int(book.rules["GROUPAGE_ROUND_KG"])
        return math.ceil(raw_kg / step) * step
    return raw_kg


# --- 2. contract and price list --------------------------------------------------------------


def contract_for(book: PriceBook, customer_no: str | None, day: date) -> Contract | None:
    if customer_no is None:
        return None
    for c in book.contracts:
        if c.customer_no == customer_no and valid_on(c.valid_from, c.valid_to, day):
            return c
    return None


def version_for(items: list, day: date):
    """The one item valid on the day; none or several is an error (decision 19)."""
    valid = [i for i in items if valid_on(i.valid_from, i.valid_to, day)]
    if len(valid) != 1:
        raise LookupError(f"{len(valid)} versions valid on {day}, expected exactly one")
    return valid[0]


def version_start(items: list, day: date) -> date:
    """Start of the one version valid on the day, for tables with many rows per version."""
    starts = {i.valid_from for i in items if valid_on(i.valid_from, i.valid_to, day)}
    if len(starts) != 1:
        raise LookupError(f"{len(starts)} versions valid on {day}, expected exactly one")
    return starts.pop()


def tariff_for(book: PriceBook, contract: Contract | None, day: date) -> Tariff:
    ref = contract.tariff_ref if contract else "STD"
    return version_for([t for t in book.tariffs if t.tariff_ref == ref], day)


# --- 3. base freight ---------------------------------------------------------------------------


def quote_tariff(book: PriceBook, customer_no: str | None, day: date) -> Tariff:
    """Quotes (decision 74): the customer's own list, else its group's, else the standard
    list valid on the day - with or without a contract; guests the standard list."""
    customer = book.customers.get(customer_no) if customer_no else None
    owners = []
    if customer is not None:
        owners += [("CUSTOMER", customer.customer_no), ("GROUP", customer.group)]
    owners.append(("STANDARD", ""))
    for owner, ref in owners:
        found = [
            t
            for t in book.tariffs
            if t.owner == owner and t.owner_ref == ref and valid_on(t.valid_from, t.valid_to, day)
        ]
        if found:
            return version_for(found, day)
    raise LookupError(f"no price list valid on {day}")


def standard_factor(
    book: PriceBook, tariff_id: str, day: date, zone: int, kg: int
) -> Decimal | None:
    """Price history of all customers (decision 90): standard list price / price of the list
    actually used, same zone and weight bracket on the day. 1 for the standard list and for
    part loads and full trucks (no groupage price list); None when either list has no price.
    """
    used = next((t for t in book.tariffs if t.tariff_id == tariff_id), None)
    if used is None or used.tariff_ref == "STD":
        return Decimal(1)
    standard = version_for([t for t in book.tariffs if t.tariff_ref == "STD"], day)
    try:
        own, std = used.line(zone, kg), standard.line(zone, kg)
    except LookupError:
        return None
    if not own.price or std.price is None or own.unit != std.unit:
        return None
    return std.price / own.price


def groupage_price(tariff: Tariff, zone: int, kg: int) -> Decimal:
    """The price list amount without the minimum charge (quote_rules)."""
    line = tariff.line(zone, kg)
    if line.price is None:
        raise PriceOnRequest(f"{tariff.tariff_id}: zone {zone}, {kg} kg on request")
    if line.unit == "PER_SHIPMENT":
        return line.price
    return money(line.price * Decimal(kg) / HUNDRED)


def groupage_base(tariff: Tariff, zone: int, kg: int) -> Decimal:
    line = tariff.line(zone, kg)
    if line.price is None:
        raise PriceOnRequest(f"{tariff.tariff_id}: zone {zone}, {kg} kg on request")
    if line.unit == "PER_SHIPMENT":
        price = line.price
    else:
        price = money(line.price * Decimal(kg) / HUNDRED)
    return max(price, tariff.minimum_charge)


def _band(items: list, km: int):
    for item in items:
        if (item.km_from < km or (item.km_from == 0 and km == 0)) and (
            item.km_to is None or km <= item.km_to
        ):
            return item
    raise LookupError(f"no km band for {km} km")


def part_load_base(book: PriceBook, day: date, km: int, ldm: Decimal) -> Decimal:
    first = version_start(book.part_load_rates, day)
    rates = [r for r in book.part_load_rates if r.valid_from == first]
    return money(_band(rates, km).price_per_ldm * ldm)


def ftl_base(book: PriceBook, day: date, km: int) -> Decimal:
    first = version_start([r for r in book.ftl_rates if r.vehicle == "40t"], day)
    rates = [r for r in book.ftl_rates if r.vehicle == "40t" and r.valid_from == first]
    rate = _band(rates, km)
    return max(money(rate.price_per_km * km), rate.min_price)


# --- 5./6. surcharges ----------------------------------------------------------------------------


def surcharge(book: PriceBook, code: str, day: date) -> SurchargeRule:
    return version_for([s for s in book.surcharges if s.code == code], day)


def diesel_month(book: PriceBook, day: date, provisional: bool = False) -> date:
    """Month before the ship date; with provisional, the latest published month up to it."""
    previous = (day.replace(day=1) - timedelta(days=1)).replace(day=1)
    if provisional and previous not in book.diesel_index:
        return max(m for m in book.diesel_index if m <= previous)
    return previous


def floater_pct(book: PriceBook, day: date, provisional: bool = False) -> Decimal:
    """Diesel floater: index of the month before the ship date, band [from, to)."""
    price = book.diesel_index[diesel_month(book, day, provisional)]
    for band in book.floater_bands:
        if band.price_from <= price < band.price_to:
            return band.pct
    raise LookupError(f"diesel price {price} outside the floater bands")


def started_hours(minutes: int, free: int) -> int:
    return max(0, math.ceil((minutes - free) / 60)) if minutes > free else 0


def _year_of(rates: list, day: date) -> int:
    start = version_start(rates, day)
    return version_year(next(r.valid_to for r in rates if r.valid_from == start))


# --- the whole calculation ------------------------------------------------------------------------


def price(
    book: PriceBook,
    req: Request,
    base_factor: Decimal | None = None,
    base_override: Decimal | None = None,
    price_zone: int | None = None,
    quote_rules: bool = False,
) -> PriceResult:
    """Price a request. The optional arguments are used by the history generator only:
    base_factor scales the base freight (noise, odd prices), base_override replaces it,
    price_zone looks the price up in another zone (odd price "wrong zone").
    """
    day = req.ship_date
    raw_kg = raw_chargeable_kg(book, req.actual_kg, req.volume_m3, req.ldm)
    stype = service_type(book, raw_kg, req.ldm)
    kg = chargeable_kg(book, stype, raw_kg)
    contract = contract_for(book, req.customer_no, day)

    if stype == "GROUPAGE":
        tariff = (
            quote_tariff(book, req.customer_no, day)
            if quote_rules
            else tariff_for(book, contract, day)
        )
        if quote_rules:
            base = groupage_price(tariff, price_zone or req.zone, kg)
        else:
            base = groupage_base(tariff, price_zone or req.zone, kg)
        tariff_id = tariff.tariff_id
    elif stype == "PART_LOAD":
        base = part_load_base(book, day, req.road_km, req.ldm)
        tariff_id = f"PART_LOAD-{_year_of(book.part_load_rates, day)}"
    else:
        base = ftl_base(book, day, req.road_km)
        tariff_id = f"FTL-{_year_of(book.ftl_rates, day)}"

    tariff_base = base
    if base_factor is not None:
        base = money(base * base_factor)
    if base_override is not None:
        base = base_override

    discount = money(base * (contract.discount_pct if contract else Decimal(0)) / HUNDRED)
    net = base - discount
    min_top_up = Decimal("0.00")
    if quote_rules and stype == "GROUPAGE" and net < tariff.minimum_charge:
        min_top_up = money(tariff.minimum_charge - net)
        net = net + min_top_up

    if contract and contract.diesel_mode == "FIXED":
        diesel_pct = contract.diesel_fixed_pct
    else:
        diesel_pct = floater_pct(book, day, provisional=quote_rules)
    diesel = money(net * diesel_pct / HUNDRED)

    catalogue_toll = surcharge(book, "TOLL", day).value
    if contract is None:
        toll = money(net * catalogue_toll / HUNDRED)
    elif contract.toll_mode == "PERCENT":
        toll = money(net * contract.toll_value / HUNDRED)
    elif contract.toll_mode == "INCLUDED":
        toll = Decimal("0.00")
    else:
        toll = money(contract.toll_value * req.road_km)

    extras: dict[str, Decimal] = {}

    def add(code: str, amount: Decimal) -> None:
        if amount:
            extras[code] = extras.get(code, Decimal("0.00")) + money(amount)

    if req.avis:
        add("AVIS", surcharge(book, "AVIS", day).value)
    if req.tail_lift_pickup:
        add("TAIL_LIFT_PICKUP", surcharge(book, "TAIL_LIFT_PICKUP", day).value)
    if req.tail_lift_delivery:
        add("TAIL_LIFT_DELIVERY", surcharge(book, "TAIL_LIFT_DELIVERY", day).value)
    if req.pallets_exchanged:
        add(
            "PALLET_EXCHANGE", surcharge(book, "PALLET_EXCHANGE", day).value * req.pallets_exchanged
        )
    if req.adr:
        add("ADR", surcharge(book, "ADR", day).value * Decimal(kg) / HUNDRED)
    if req.service_level == "EXPRESS":
        add("EXPRESS", net * surcharge(book, "EXPRESS", day).value / HUNDRED)
    if req.service_level == "FIXED_DAY":
        add("FIXED_DAY", surcharge(book, "FIXED_DAY", day).value)
    if req.service_level == "FIXED_TIME":
        add("FIXED_TIME", surcharge(book, "FIXED_TIME", day).value)
    if req.island:
        add("ISLAND", surcharge(book, "ISLAND", day).value)
    if req.waiting_minutes:
        rule = surcharge(book, "WAITING_TIME", day)
        add("WAITING_TIME", rule.value * started_hours(req.waiting_minutes, rule.free_minutes or 0))

    insurance = Decimal("0.00")
    if req.goods_value is not None:
        rule = surcharge(book, "INSURANCE", day)
        insurance = max(money(req.goods_value * rule.value / HUNDRED), rule.minimum or Decimal(0))

    result = PriceResult(
        service_type=stype,
        chargeable_kg=kg,
        contract_id=contract.contract_id if contract else None,
        tariff_id=tariff_id,
        tariff_base=tariff_base,
        base_freight=base,
        discount=discount,
        net_freight=net,
        diesel_pct=diesel_pct,
        diesel=diesel,
        toll=toll,
        extras=extras,
        insurance=insurance,
    )
    result.min_top_up = min_top_up
    result.diesel_month = diesel_month(book, day, provisional=quote_rules)
    add_cost(book, req, result, catalogue_toll, provisional=quote_rules)
    return result


# --- 7. cost -------------------------------------------------------------------------------------


def subcontractor_for(book: PriceBook, req: Request) -> str:
    """The subcontractor serving the delivery area (first digit of the delivery postcode)."""
    area = req.to_plz
    for sub in book.subcontractors:
        if area[0] in sub.areas:
            return sub.sub_id
    raise LookupError(f"no subcontractor for area {area[:2]}")


def add_cost(
    book: PriceBook,
    req: Request,
    result: PriceResult,
    toll_pct: Decimal,
    provisional: bool = False,
) -> None:
    day = req.ship_date
    sub_id = subcontractor_for(book, req)
    kg = result.chargeable_kg
    if result.service_type == "GROUPAGE":
        lines = [c for c in book.cost_lines if c.sub_id == sub_id]
        first = version_start(lines, day)
        for line in lines:
            if (
                line.valid_from == first
                and line.zone == req.zone
                and line.kg_from < kg <= line.kg_to
            ):
                if line.unit == "PER_SHIPMENT":
                    cost = line.cost
                else:
                    cost = money(line.cost * Decimal(kg) / HUNDRED)
                break
        else:
            raise LookupError(f"no cost line {sub_id} zone {req.zone} {kg} kg")
    else:
        rates = [r for r in book.ftl_costs if r.vehicle == "40t"]
        first = version_start(rates, day)
        rate = _band([r for r in rates if r.valid_from == first], req.road_km)
        cost = money(rate.cost_per_km * req.road_km)
        if result.service_type == "PART_LOAD":
            cost = money(cost * req.ldm / book.rules["TRUCK_LDM"] * book.part_load_cost_factor)

    result.sub_id = sub_id
    result.cost_freight = cost
    result.cost_diesel = money(cost * floater_pct(book, day, provisional) / HUNDRED)
    result.cost_toll = money(cost * toll_pct / HUNDRED)

    def extra(code: str) -> Decimal:
        return version_for([e for e in book.cost_extras if e.code == code], day).value

    costs: dict[str, Decimal] = {}
    if req.avis:
        costs["AVIS"] = extra("AVIS")
    stops = int(req.tail_lift_pickup) + int(req.tail_lift_delivery)
    if stops:
        costs["TAIL_LIFT"] = money(extra("TAIL_LIFT") * stops)
    if req.pallets_exchanged:
        costs["PALLET_EXCHANGE"] = money(extra("PALLET_EXCHANGE") * req.pallets_exchanged)
    if req.adr:
        costs["ADR"] = money(extra("ADR") * Decimal(kg) / HUNDRED)
    if req.island:
        costs["ISLAND"] = extra("ISLAND")
    if req.goods_value is not None:
        costs["INSURANCE"] = money(req.goods_value * extra("INSURANCE_PCT") / HUNDRED)
    result.cost_extras = costs
