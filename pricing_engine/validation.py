"""Step 1 (second part): checks that need rules, dates or reference lists.

docs/pricing_rules.md, step 1. The models already checked types, positive dimensions,
ADR UN numbers and insurance value. Here: size and weight limits (MAX_LENGTH_CM,
MAX_WIDTH_CM, MAX_HEIGHT_CM, MAX_UNIT_WEIGHT_KG), known packaging, service levels and
customer, known postcodes, pickup not in the past and on a working day (weekends and
public holidays of the pickup's federal state, package holidays).
"""

from __future__ import annotations

from datetime import date
from functools import lru_cache

import holidays

from pricing_engine.models import EngineMessage, QuoteRequest
from pricing_engine.reference import ReferenceSnapshot

# State names as they appear in ref.postal_code (German and English) -> holiday region code.
STATE_CODES = {
    "Baden-Württemberg": "BW",
    "Bayern": "BY",
    "Bavaria": "BY",
    "Berlin": "BE",
    "Land Berlin": "BE",
    "Brandenburg": "BB",
    "Bremen": "HB",
    "Hamburg": "HH",
    "Hessen": "HE",
    "Mecklenburg-Vorpommern": "MV",
    "Mecklenburg-Western Pomerania": "MV",
    "Niedersachsen": "NI",
    "Lower Saxony": "NI",
    "Nordrhein-Westfalen": "NW",
    "Rheinland-Pfalz": "RP",
    "Saarland": "SL",
    "Sachsen": "SN",
    "Saxony": "SN",
    "Sachsen-Anhalt": "ST",
    "Saxony-Anhalt": "ST",
    "Schleswig-Holstein": "SH",
    "Thüringen": "TH",
    "Thuringia": "TH",
}


@lru_cache(maxsize=64)
def _holidays(year: int, region: str | None) -> holidays.HolidayBase:
    return holidays.Germany(years=year, subdiv=region)


def holiday_name(day: date, state: str | None) -> str | None:
    """Name of the public holiday on that day in the state (nationwide if state unknown)."""
    return _holidays(day.year, STATE_CODES.get(state or "")).get(day)


def validate(
    request: QuoteRequest, snap: ReferenceSnapshot, check_pickup_date: bool = True
) -> list[EngineMessage]:
    """All step 1 errors at once. check_pickup_date=False only for re-pricing past shipments."""
    errors: list[EngineMessage] = []

    def err(code: str, message: str, field: str | None = None) -> None:
        errors.append(EngineMessage(code=code, message=message, step=1, field=field))

    limits = {
        "length_cm": snap.rule("MAX_LENGTH_CM"),
        "width_cm": snap.rule("MAX_WIDTH_CM"),
        "height_cm": snap.rule("MAX_HEIGHT_CM"),
    }
    max_unit_kg = snap.rule("MAX_UNIT_WEIGHT_KG")
    for i, line in enumerate(request.lines, start=1):
        where = f"lines.{i}"
        if snap.packaging_type(line.packaging_code) is None:
            err(
                "PACKAGING_UNKNOWN",
                f"line {i}: packaging '{line.packaging_code}' is unknown",
                f"{where}.packaging_code",
            )
        for name, limit in limits.items():
            value = getattr(line, name)
            if value > limit:
                err(
                    "DIMENSION_TOO_LARGE",
                    f"line {i}: {name.split('_')[0]} {value} cm is more than {limit} cm",
                    f"{where}.{name}",
                )
        unit_kg = line.line_weight_kg / line.quantity
        if unit_kg > max_unit_kg:
            err(
                "WEIGHT_TOO_HIGH",
                f"line {i}: {unit_kg:.1f} kg per package is more than {max_unit_kg} kg",
                f"{where}.weight",
            )

    for level in request.service_levels:
        if snap.service_level(level) is None:
            err("SERVICE_LEVEL_UNKNOWN", f"service level '{level}' is unknown", "service_levels")

    if request.customer_no is not None and snap.customer(request.customer_no) is None:
        err("CUSTOMER_UNKNOWN", f"customer {request.customer_no} is unknown", "customer_no")

    if request.pickup.country == "DE" and request.delivery.country == "DE":
        geo = snap.geography_for(request.pickup.plz, request.delivery.plz)
        if geo is None:
            err("POSTCODE_UNKNOWN", "postcodes were not looked up", "pickup.plz")
        elif geo.problem_code:
            err(geo.problem_code, geo.problem or "", "pickup.plz")

    if not check_pickup_date:
        pass
    elif request.pickup_date < snap.today:
        err(
            "PICKUP_IN_PAST",
            f"pickup date {request.pickup_date} is before today ({snap.today})",
            "pickup_date",
        )
    elif request.pickup_date.weekday() >= 5:
        err(
            "PICKUP_NOT_WORKING_DAY",
            f"pickup date {request.pickup_date} is a {request.pickup_date:%A}",
            "pickup_date",
        )
    else:
        geo = snap.geography_for(request.pickup.plz, request.delivery.plz)
        state = geo.start.state if geo is not None and geo.start is not None else None
        name = holiday_name(request.pickup_date, state)
        if name:
            err(
                "PICKUP_NOT_WORKING_DAY",
                f"pickup date {request.pickup_date} is a public "
                f"holiday ({name}) in {state or 'Germany'}",
                "pickup_date",
            )
    return errors
