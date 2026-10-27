"""Step 4: service type, chargeable weight rounding and the FTL vehicle.

docs/pricing_rules.md, step 4. Rules: ref.service_type_rule, TRUCK_LDM, TRUCK_MAX_KG,
GROUPAGE_ROUND_KG, VEHICLE_7_5T_MAX_KG/_LDM, VEHICLE_12T_MAX_KG/_LDM.
"""

from __future__ import annotations

from dataclasses import dataclass

from pricing_engine.models import EngineMessage, Measures
from pricing_engine.reference import ReferenceSnapshot
from pricing_engine.rounding import ceil_to_step

PER_SHIPMENT_MAX_KG = 100  # groupage up to 100 kg is priced per shipment (decision 47)


@dataclass(frozen=True)
class ServiceChoice:
    service_type: str | None
    vehicle: str | None
    problem: EngineMessage | None = None


def over_truck_capacity(m: Measures, snap: ReferenceSnapshot) -> bool:
    return m.raw_chargeable_kg > snap.rule("TRUCK_MAX_KG") or m.ldm > snap.rule("TRUCK_LDM")


def vehicle_for(m: Measures, snap: ReferenceSnapshot) -> str:
    """Smallest truck that carries the actual weight and the loading metres."""
    if m.actual_kg <= snap.rule("VEHICLE_7_5T_MAX_KG") and m.ldm <= snap.rule(
        "VEHICLE_7_5T_MAX_LDM"
    ):
        return "7.5t"
    if m.actual_kg <= snap.rule("VEHICLE_12T_MAX_KG") and m.ldm <= snap.rule("VEHICLE_12T_MAX_LDM"):
        return "12t"
    return "40t"


def choose(m: Measures, dedicated_truck: bool, snap: ReferenceSnapshot) -> ServiceChoice:
    """First service type (by priority) whose kg and ldm limits the shipment fits."""
    if over_truck_capacity(m, snap):
        return ServiceChoice(
            None,
            None,
            EngineMessage(
                code="OVER_TRUCK_CAPACITY",
                message=(
                    f"{m.raw_chargeable_kg} kg / {m.ldm} ldm is more than one full truck "
                    f"({snap.rule('TRUCK_MAX_KG')} kg / {snap.rule('TRUCK_LDM')} ldm)"
                ),
                step=4,
            ),
        )
    if dedicated_truck:
        return ServiceChoice("FTL", vehicle_for(m, snap))
    for rule in sorted(snap.service_type_rules, key=lambda r: r.priority):
        if m.raw_chargeable_kg <= rule.max_chargeable_kg and m.ldm <= rule.max_ldm:
            vehicle = vehicle_for(m, snap) if rule.service_type == "FTL" else None
            return ServiceChoice(rule.service_type, vehicle)
    return ServiceChoice(
        None,
        None,
        EngineMessage(code="OVER_TRUCK_CAPACITY", message="no service type fits", step=4),
    )


def chargeable_kg(service_type: str, raw_kg: int, snap: ReferenceSnapshot) -> int:
    """Groupage over 100 kg is rounded up to GROUPAGE_ROUND_KG; otherwise whole kg."""
    if service_type == "GROUPAGE" and raw_kg > PER_SHIPMENT_MAX_KG:
        return ceil_to_step(raw_kg, int(snap.rule("GROUPAGE_ROUND_KG")))
    return raw_kg
