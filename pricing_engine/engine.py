"""The pricing engine: a request and a reference snapshot in, priced quote options out.

price(request, snapshot)   pure: the 16 steps of docs/pricing_rules.md, no database
price_options(request)     loads the snapshot (cached per price date) and the request's
                           geography as api_user, then calls price()
recompute(trace)           prices again from a stored calculation trace (must be identical)

Steps 1-8 (validation, measures, service type, geography, price list, base freight,
discount) are shared by all options; steps 9-16 run once per service level.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import psycopg

from pricing_engine import base as base_step
from pricing_engine import cost as cost_step
from pricing_engine import decision as decision_step
from pricing_engine import diesel as diesel_step
from pricing_engine import discount as discount_step
from pricing_engine import history as history_step
from pricing_engine import location as location_step
from pricing_engine import service_type as service_step
from pricing_engine import surcharges as surcharge_step
from pricing_engine import tariff as tariff_step
from pricing_engine import toll as toll_step
from pricing_engine import totals as totals_step
from pricing_engine.measure import measure_goods
from pricing_engine.models import (
    EngineMessage,
    HistoryResult,
    Measures,
    PriceLine,
    QuoteOption,
    QuoteRequest,
    QuoteResult,
)
from pricing_engine.reference import (
    MissingReference,
    ReferenceSnapshot,
    from_json,
    load_geography,
    load_snapshot,
    subset_for,
    to_json,
)
from pricing_engine.rounding import round_to
from pricing_engine.trace import Trace, jsonable
from pricing_engine.validation import validate

ENGINE_VERSION = "1.0.0"
LEVEL_ORDER = ("STANDARD", "EXPRESS", "FIXED_DAY", "FIXED_TIME")
WAITING_NOTE = EngineMessage(
    code="WAITING_TIME_NOT_QUOTED",
    message="waiting time is not part of the quote; it is invoiced per started hour after "
    "the free time (quote terms)",
    step=9,
)


def option_levels(request: QuoteRequest) -> list[str]:
    """STANDARD plus the requested levels, in a fixed order."""
    wanted = {"STANDARD", *request.service_levels}
    return [lv for lv in LEVEL_ORDER if lv in wanted] + sorted(wanted - set(LEVEL_ORDER))


def _msg(code: str, message: str, step: int) -> EngineMessage:
    return EngineMessage(code=code, message=message, step=step)


def price(
    request: QuoteRequest,
    snap: ReferenceSnapshot,
    measures: Measures | None = None,
    check_pickup_date: bool = True,
) -> QuoteResult:
    """Price a request with the rows of one snapshot (pure function).

    For re-pricing past shipments only (scripts/crosscheck_pricing.py): measures replaces
    step 3 (the history has totals, no packages) and check_pickup_date=False skips the
    booking checks "not in the past, on a working day".
    """
    trace = Trace()
    geo = snap.geography_for(request.pickup.plz, request.delivery.plz)
    zone = geo.zone if geo is not None else None

    def result(status: str, **kw: Any) -> QuoteResult:
        subset = subset_for(
            snap,
            customer_no=request.customer_no,
            from_plz=request.pickup.plz,
            to_plz=request.delivery.plz,
            zone=zone,
        )
        full_trace = {
            "engine_version": ENGINE_VERSION,
            "price_date": snap.price_date.isoformat(),
            "today": snap.today.isoformat(),
            "request": request.model_dump(mode="json"),
            "steps": trace.steps,
            "snapshot": to_json(subset),
        }
        return QuoteResult(
            request_id=request.request_id,
            status=status,
            price_date=snap.price_date,  # type: ignore[arg-type]
            engine_version=ENGINE_VERSION,
            trace=full_trace,
            **kw,
        )

    # Step 1: input checks that need the snapshot.
    errors = validate(request, snap, check_pickup_date)
    if errors:
        trace.add(1, "validation", errors=errors)
        return result("REJECTED_INPUT", errors=tuple(errors))

    # Step 3: measures (chargeable weight before the groupage rounding).
    if measures is None:
        measures = measure_goods(request.lines, snap)
    warnings: list[EngineMessage] = [WAITING_NOTE]
    unpriced: list[EngineMessage] = []

    # Out of scope and step 4: service type.
    customer = snap.customer(request.customer_no) if request.customer_no else None
    if request.temperature_controlled:
        unpriced.append(_msg("OUT_OF_SCOPE", "temperature-controlled transport is not offered", 4))
    if request.pickup.country != "DE" or request.delivery.country != "DE":
        unpriced.append(_msg("OUT_OF_SCOPE", "only German domestic transport is offered", 5))
    if customer is not None and customer.status == "BLOCKED":
        unpriced.append(_msg("OUT_OF_SCOPE", f"customer {customer.customer_no} is blocked", 6))
    if customer is not None and customer.status == "INACTIVE":
        warnings.append(
            _msg("CUSTOMER_INACTIVE", f"customer {customer.customer_no} is marked inactive", 6)
        )
    choice = service_step.choose(measures, request.dedicated_truck, snap)
    if choice.problem is not None:
        unpriced.append(choice.problem)
    if unpriced:
        trace.add(4, "unpriced", reasons=unpriced)
        return result(
            "NEEDS_APPROVAL", measures=measures, unpriced=tuple(unpriced), warnings=tuple(warnings)
        )
    stype, vehicle = choice.service_type, choice.vehicle
    kg = service_step.chargeable_kg(stype, measures.raw_chargeable_kg, snap)  # type: ignore[arg-type]
    measures = measures.model_copy(update={"chargeable_kg": kg})
    trace.add(3, "measures", **measures.model_dump())
    trace.add(4, "service_type", service_type=stype, vehicle=vehicle)

    # Step 5: geography and location review.
    assert geo is not None and geo.road_km is not None and geo.zone is not None
    km, zone_no = geo.road_km, geo.zone
    review = location_step.review_reasons(geo, snap)
    islands = location_step.island_ends(geo)
    trace.add(
        5,
        "location",
        from_plz=geo.from_plz,
        to_plz=geo.to_plz,
        road_km=km,
        straight_km=geo.straight_km,
        zone=zone_no,
        zone_method=geo.zone_method,
        decisive_plz2=geo.decisive_plz2,
        island_ends=islands,
        accuracy=[geo.start.accuracy, geo.end.accuracy],  # type: ignore[union-attr]
        review=[r.code for r in review],
    )

    # Step 6: customer, contract, price list.
    pl = tariff_step.price_list_for(snap, customer)
    contract = pl.contract
    trace.add(
        6,
        "price_list",
        customer_no=request.customer_no,
        contract_id=contract.contract_id if contract else None,
        tariff_id=pl.tariff.tariff_id if pl.tariff else None,
        level=pl.level,
        discount_pct=contract.discount_pct if contract else None,
    )
    if pl.problem is not None:
        trace.add(6, "unpriced", reasons=[pl.problem])
        return result(
            "NEEDS_APPROVAL", measures=measures, unpriced=(pl.problem,), warnings=tuple(warnings)
        )

    # Step 7: base freight (price list, else history fallback).
    if stype == "GROUPAGE":
        bf = (
            base_step.groupage_base(snap, pl.tariff, zone_no, kg)
            if pl.tariff
            else base_step.BaseFreight(None)
        )
    elif stype == "PART_LOAD":
        bf = base_step.part_load_base(snap, km, measures.ldm)
    else:
        bf = base_step.ftl_base(snap, km, vehicle)  # type: ignore[arg-type]
    if bf.line is None:
        band = history_step.band_for(snap, stype, kg, measures.ldm)
        row = None
        per_shipment = stype == "GROUPAGE" and kg <= service_step.PER_SHIPMENT_MAX_KG
        if band is not None and not per_shipment:
            row = history_step.lane_row(
                snap,
                request.customer_no,
                request.pickup.plz,
                request.delivery.plz,
                stype,
                band.band_code,
            )
        bf = base_step.history_fallback(snap, row, stype, kg, km, bf.reasons)
    if bf.line is None:
        reasons = (
            *bf.reasons,
            _msg(
                "NO_TARIFF_NO_HISTORY",
                f"no {stype.lower()} price list "
                f"price on {snap.price_date} and no price history for the lane",
                7,
            ),
        )
        trace.add(7, "unpriced", reasons=reasons)
        return result(
            "NEEDS_APPROVAL", measures=measures, unpriced=reasons, warnings=tuple(warnings)
        )
    review += list(bf.reasons)
    warnings += list(bf.warnings)
    trace.add(
        7,
        "base_freight",
        line=bf.line,
        price_source=bf.price_source,
        tariff_id=bf.tariff_id,
        detail=bf.detail,
    )

    # Step 8: discount and minimum charge (the minimum belongs to the price list).
    minimum = bf.minimum_charge if bf.price_source == "TARIFF" else None
    nb = discount_step.apply(snap, bf.amount, contract, minimum)
    trace.add(
        8,
        "discount",
        discount=nb.discount,
        minimum_top_up=nb.minimum_line.amount if nb.minimum_line else None,
        net_base=nb.net_base,
    )

    # Steps 10 and 11 do not depend on the service level: diesel and toll lines.
    shared: list[PriceLine] = [bf.line] + [x for x in (nb.discount_line, nb.minimum_line) if x]
    floater_pct = None
    try:
        floater = diesel_step.floater(snap)
        floater_pct = floater.pct
        if floater.warning:
            warnings.append(floater.warning)
    except MissingReference as exc:
        floater = None
        if contract is None or contract.diesel_mode != "FIXED":
            review.append(_msg("REFERENCE_DATA_MISSING", f"diesel: {exc}", 10))
    rate = (
        diesel_step.DieselRate(contract.diesel_fixed_pct, contract.contract_id)  # type: ignore[arg-type]
        if contract is not None and contract.diesel_mode == "FIXED"
        else floater
    )
    if rate is not None:
        shared.append(diesel_step.line(snap, nb.net_base, rate))
        trace.add(10, "diesel", pct=rate.pct, source=rate.source)
    try:
        toll_line = toll_step.line(snap, contract, stype, vehicle, nb.net_base, km)  # type: ignore[arg-type]
        if toll_line is not None:
            shared.append(toll_line)
        trace.add(11, "toll", mode=contract.toll_mode if contract else "CATALOGUE", line=toll_line)
    except MissingReference as exc:
        review.append(_msg("REFERENCE_DATA_MISSING", f"toll: {exc}", 11))

    # Step 15 does not depend on the service level either.
    hist: HistoryResult = history_step.check(
        snap,
        customer_no=request.customer_no,
        from_plz=request.pickup.plz,
        to_plz=request.delivery.plz,
        service_type=stype,
        chargeable_kg=kg,
        ldm=measures.ldm,  # type: ignore[arg-type]
        road_km=km,
        standard_base=history_step.standard_equivalent(
            snap,
            bf.tariff_id if bf.price_source == "TARIFF" and stype == "GROUPAGE" else None,
            zone_no,
            kg,
            bf.amount,
        ),
        net_base=nb.net_base,
    )
    goods_value = request.goods_value_eur if request.insurance else None

    options = []
    for level in option_levels(request):
        sl = snap.service_level(level)
        found = surcharge_step.triggers(request, sl.charge_code if sl else None, measures, islands)
        extra_lines, extra_reasons = surcharge_step.price(
            snap, found, m=measures, net_base=nb.net_base, road_km=km, goods_value=goods_value
        )
        lines = totals_step.with_vat(snap, shared + extra_lines)
        trace.add(9, "lines", option=level, lines=lines)
        net, vat, gross = totals_step.totals(lines)
        trace.add(12, "totals", option=level, net=net, vat=vat, gross=gross)
        cost, cost_reasons = cost_step.estimate(
            snap,
            service_type=stype,
            to_plz=request.delivery.plz,
            zone=zone_no,  # type: ignore[arg-type]
            m=measures,
            road_km=km,
            vehicle=vehicle,
            floater_pct=floater_pct,
            triggers=found,
            goods_value=goods_value,
        )
        trace.add(13, "cost", option=level, sub_id=cost.sub_id, lines=cost.lines, total=cost.total)
        margin = totals_step.margin_pct(net, cost.total)
        trace.add(
            14,
            "margin",
            option=level,
            margin_pct=margin,
            margin_display=None if margin is None else round_to(margin, 1),
        )
        trace.add(
            15,
            "history",
            option=level,
            **hist.model_dump(),
            value_display=None if hist.value is None else round_to(hist.value, 2),
        )
        decision = decision_step.decide(
            snap,
            service_type=stype,
            margin_pct=margin,
            gross=gross,
            history=hist,  # type: ignore[arg-type]
            price_source=bf.price_source,
            review_reasons=review + extra_reasons + cost_reasons,
        )
        trace.add(16, "decision", option=level, status=decision.status, reasons=decision.reasons)
        base_per_100kg = history_step.per_unit(nb.net_base, "GROUPAGE", kg, km)
        options.append(
            QuoteOption(
                service_level=level,
                service_type=stype,
                vehicle=vehicle,  # type: ignore[arg-type]
                price_source=bf.price_source,  # type: ignore[arg-type]
                customer_no=request.customer_no,
                contract_id=contract.contract_id if contract else None,
                tariff_id=bf.tariff_id if bf.price_source == "TARIFF" else None,
                zone=zone_no,
                road_km=km,
                lines=tuple(lines),
                net_base=nb.net_base,
                discount=nb.discount,
                net_total=net,
                vat=vat,
                gross_total=gross,
                cost=cost,
                margin_pct=margin,
                base_per_100kg=base_per_100kg,
                history=hist,
                decision=decision,
            )
        )
    return result("PRICED", measures=measures, options=tuple(options), warnings=tuple(warnings))


def recompute(trace: dict[str, Any]) -> QuoteResult:
    """Price the request of a stored trace again with the snapshot rows stored in it."""
    request = QuoteRequest.model_validate(trace["request"])
    return price(request, from_json(trace["snapshot"]))


def same_result(a: QuoteResult, b: QuoteResult) -> bool:
    """True if two results are identical (amounts, lines, decisions and trace)."""
    return jsonable(a) == jsonable(b)


class SnapshotCache:
    """Snapshots per (price date, today); a long-running API clears it after rule loads."""

    def __init__(self) -> None:
        self._items: dict[tuple[date, date], ReferenceSnapshot] = {}

    def get(self, conn: psycopg.Connection, price_date: date, today: date) -> ReferenceSnapshot:
        key = (price_date, today)
        if key not in self._items:
            self._items[key] = load_snapshot(conn, price_date, today)
        return self._items[key]

    def clear(self) -> None:
        self._items.clear()


CACHE = SnapshotCache()


def prepare(
    conn: psycopg.Connection,
    request: QuoteRequest,
    today: date | None = None,
    cache: SnapshotCache = CACHE,
) -> ReferenceSnapshot:
    """Snapshot of the pickup date plus the request's geography (step 2)."""
    snap = cache.get(conn, request.pickup_date, today or date.today())
    if request.pickup.country == "DE" and request.delivery.country == "DE":
        snap = snap.with_geography(
            load_geography(conn, request.pickup.plz, request.delivery.plz, request.pickup_date)
        )
    return snap


def price_options(
    request: QuoteRequest, conn: psycopg.Connection | None = None, today: date | None = None
) -> QuoteResult:
    """Price STANDARD and every requested service level (connects as api_user if needed)."""
    if conn is None:
        from pricing_engine.geo import connect_api

        with connect_api() as own:
            return price(request, prepare(own, request, today))
    return price(request, prepare(conn, request, today))
