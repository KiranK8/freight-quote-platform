"""Step 11: toll.

docs/pricing_rules.md, step 11.
  contract PERCENT   net base x contract %
  contract INCLUDED  no line
  contract PER_KM    contract EUR per km x road km
  no contract        GROUPAGE / PART_LOAD: net base x catalogue TOLL %
                     FTL: road km x TOLL_KM_SHARE x ct/km of the vehicle's toll class / 100
                     (decision 73)
"""

from __future__ import annotations

from decimal import Decimal

from pricing_engine.models import PriceLine
from pricing_engine.reference import Contract, MissingReference, ReferenceSnapshot
from pricing_engine.rounding import HUNDRED, fmt_number, money, percent_of


def catalogue_pct(snap: ReferenceSnapshot) -> tuple[Decimal, str]:
    rule = snap.surcharge("TOLL")
    return rule.value, rule.surcharge_id


def ftl_rate_per_km(snap: ReferenceSnapshot, vehicle: str) -> tuple[Decimal, str]:
    """EUR per road km: TOLL_KM_SHARE x ct/km of the vehicle's class / 100 (unrounded)."""
    cls = next((v for v in snap.vehicle_toll_classes if v.vehicle == vehicle), None)
    if cls is None:
        raise MissingReference("vehicle_toll_class", f"no toll class for {vehicle}")
    co2 = int(snap.rule("TOLL_CO2_CLASS"))
    rows = [
        t
        for t in snap.toll_rates
        if (t.weight_class, t.axles, t.emission_class, t.co2_class)
        == (cls.toll_weight_class, cls.toll_axles, cls.toll_emission_class, co2)
    ]
    if len(rows) != 1:
        raise MissingReference(
            "toll_rate", f"{len(rows)} rates for {vehicle} (CO2 class {co2}) on {snap.price_date}"
        )
    share = snap.rule("TOLL_KM_SHARE")
    source = f"TOLL_RATE-{rows[0].valid_from:%Y%m%d}/{vehicle}/CO2-{co2}"
    return share * rows[0].ct_per_km / HUNDRED, source


def line(
    snap: ReferenceSnapshot,
    contract: Contract | None,
    service_type: str,
    vehicle: str | None,
    net_base: Decimal,
    road_km: int,
) -> PriceLine | None:
    name = snap.charge_type("TOLL").name_en
    if contract is not None:
        if contract.toll_mode == "INCLUDED":
            return None
        if contract.toll_mode == "PERCENT":
            pct = contract.toll_value  # type: ignore[assignment]
            return PriceLine(
                charge_code="TOLL",
                description=f"{name} {fmt_number(pct)} % (contract)",
                basis="PERCENT",
                rate=pct,
                quantity=net_base,
                unit="EUR",
                amount=percent_of(net_base, pct),
                source_rule_id=contract.contract_id,
            )
        if contract.toll_mode == "PER_KM":
            per_km = contract.toll_value  # type: ignore[assignment]
            return PriceLine(
                charge_code="TOLL",
                description=f"{name} {fmt_number(per_km)} EUR/km (contract)",
                basis="PER_KM",
                rate=per_km,
                quantity=Decimal(road_km),
                unit="km",
                amount=money(per_km * road_km),
                source_rule_id=contract.contract_id,
            )
        raise MissingReference(contract.contract_id, f"unknown toll mode {contract.toll_mode}")
    if service_type == "FTL":
        per_km, source = ftl_rate_per_km(snap, vehicle or "40t")
        return PriceLine(
            charge_code="TOLL",
            description=f"{name} ({road_km} km x toll share)",
            basis="PER_KM",
            rate=per_km,
            quantity=Decimal(road_km),
            unit="km",
            amount=money(per_km * road_km),
            source_rule_id=source,
        )
    pct, source = catalogue_pct(snap)
    return PriceLine(
        charge_code="TOLL",
        description=f"{name} {fmt_number(pct)} %",
        basis="PERCENT",
        rate=pct,
        quantity=net_base,
        unit="EUR",
        amount=percent_of(net_base, pct),
        source_rule_id=source,
    )
