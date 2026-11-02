"""Reading and checking a request body: structure first, then the business rules.

parse_body(data)                    structure (types, required, no unknown fields)
validate_body(body, auth, context)  business rules, all errors at once:
  - who asks: customer from the login, guest with e-mail, terms accepted
  - pickup on a working day of the pickup's federal state, from PICKUP_LEAD_WORKING_DAYS
    working days after today up to PICKUP_MAX_DAYS_AHEAD days ahead
  - postcodes: 5 digits and existing in Germany
  - goods: at least one line, known packaging, dimensions > 0 and within the packaging and
    MAX_* limits (missing ones only where the packaging has a default), weight > 0, total
    actual weight <= TRUCK_MAX_KG
  - ADR needs 4-digit UN numbers, insurance needs the goods value, fixed appointments a date
The clock ("today") is part of the ValidationContext, so tests use a fixed day.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from common.contracts.errors import texts
from common.contracts.messages import AuthContext, ErrorItem, GoodsLine, QuoteRequestBody
from pricing_engine.reference import Packaging, ReferenceSnapshot
from pricing_engine.validation import holiday_name

EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+\Z")
UN_RE = re.compile(r"[0-9]{4}\Z")
PLZ_RE = re.compile(r"[0-9]{5}\Z")
WEEKDAYS_DE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")


@dataclass(frozen=True)
class Located:
    """Result of a postcode lookup: ok, or the error code (POSTCODE_INVALID/UNKNOWN)."""

    ok: bool
    state: str | None = None
    code: str | None = None


@dataclass(frozen=True)
class ValidationContext:
    today: date
    rule: Callable[[str], Decimal]
    packaging: dict[str, Packaging]
    locate: Callable[[str], Located]
    service_levels: frozenset[str] = field(
        default=frozenset({"STANDARD", "EXPRESS", "FIXED_DAY", "FIXED_TIME"})
    )


def context_from_snapshot(
    snap: ReferenceSnapshot, today: date, locate: Callable[[str], Located]
) -> ValidationContext:
    return ValidationContext(
        today=today,
        rule=snap.rule,
        packaging={p.code: p for p in snap.packaging},
        locate=locate,
        service_levels=frozenset(s.code for s in snap.service_levels),
    )


def error(code: str, field_path: str | None, detail: Any = None) -> ErrorItem:
    de, en = texts(code, detail)
    return ErrorItem(field=field_path, code=code, message_de=de, message_en=en)


def json_path(loc: tuple) -> str | None:
    """("lines", 0, "height_cm") -> "lines[0].height_cm"."""
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else str(part)
    return out or None


def parse_body(data: Any) -> tuple[QuoteRequestBody | None, list[ErrorItem]]:
    """Structure check; errors with codes instead of exceptions."""
    try:
        return QuoteRequestBody.model_validate(data), []
    except ValidationError as exc:
        errors = []
        for e in exc.errors():
            path = json_path(e["loc"])
            kind = e["type"]
            if kind == "missing":
                errors.append(error("FIELD_REQUIRED", path))
            elif kind == "extra_forbidden":
                errors.append(error("FIELD_NOT_ALLOWED", path))
            elif path == "schema_version":
                errors.append(error("SCHEMA_VERSION_UNSUPPORTED", path, e.get("input")))
            elif path and path.startswith("service_levels"):
                errors.append(error("SERVICE_LEVEL_UNKNOWN", path, e.get("input")))
            elif path in ("pickup.date", "delivery.date", "delivery.deadline", "fixed_date"):
                errors.append(error("FIELD_INVALID", path, "date YYYY-MM-DD"))
            else:
                errors.append(error("FIELD_INVALID", path, e["msg"]))
        return None, errors


def is_working_day(day: date, state: str | None) -> bool:
    return day.weekday() < 5 and holiday_name(day, state) is None


def add_working_days(day: date, n: int, state: str | None) -> date:
    while n > 0:
        day += timedelta(days=1)
        if is_working_day(day, state):
            n -= 1
    return day


def _check_place(
    prefix: str, plz: str, country: str, ctx: ValidationContext, errors: list[ErrorItem]
) -> Located | None:
    if country != "DE":
        return None  # not rejected: the engine sends it to review as OUT_OF_SCOPE (decision 79)
    if not PLZ_RE.match(plz.strip()):
        errors.append(error("POSTCODE_INVALID", f"{prefix}.plz"))
        return None
    found = ctx.locate(plz.strip())
    if not found.ok:
        errors.append(error(found.code or "POSTCODE_UNKNOWN", f"{prefix}.plz"))
        return None
    return found


def validate_body(
    body: QuoteRequestBody, auth: AuthContext, ctx: ValidationContext
) -> list[ErrorItem]:
    errors: list[ErrorItem] = []

    # who asks
    if auth.kind == "CUSTOMER" and not auth.customer_id:
        errors.append(error("LOGIN_REQUIRED", None))
    if auth.kind == "CUSTOMER" and body.guest is not None:
        errors.append(error("GUEST_NOT_ALLOWED", "guest"))
    if auth.kind == "GUEST":
        email = body.guest.email if body.guest else None
        if not email:
            errors.append(error("GUEST_EMAIL_REQUIRED", "guest.email"))
        elif not EMAIL_RE.match(email):
            errors.append(error("GUEST_EMAIL_INVALID", "guest.email"))
    if not body.terms_accepted:
        errors.append(error("TERMS_NOT_ACCEPTED", "terms_accepted"))
    if body.replaces_quote_no and body.previous_request_id:
        errors.append(error("REPLACE_TWICE", "replaces_quote_no"))

    # places
    start = _check_place("pickup", body.pickup.plz, body.pickup.country, ctx, errors)
    _check_place("delivery", body.delivery.plz, body.delivery.country, ctx, errors)

    # dates
    state = start.state if start else None
    pickup = body.pickup.date
    earliest = add_working_days(ctx.today, int(ctx.rule("PICKUP_LEAD_WORKING_DAYS")), state)
    latest = ctx.today + timedelta(days=int(ctx.rule("PICKUP_MAX_DAYS_AHEAD")))
    if pickup < ctx.today:
        errors.append(error("PICKUP_IN_PAST", "pickup.date"))
    elif not is_working_day(pickup, state):
        holiday = holiday_name(pickup, state)
        detail = (
            (holiday, holiday)
            if holiday
            else (WEEKDAYS_DE[pickup.weekday()], pickup.strftime("%A"))
        )
        errors.append(error("PICKUP_NOT_WORKING_DAY", "pickup.date", detail))
    elif pickup < earliest:
        errors.append(error("PICKUP_TOO_EARLY", "pickup.date", earliest.strftime("%d.%m.%Y")))
    elif pickup > latest:
        errors.append(error("PICKUP_TOO_FAR", "pickup.date", latest.strftime("%d.%m.%Y")))
    for path, day in (
        ("delivery.date", body.delivery.date),
        ("delivery.deadline", body.delivery.deadline),
        ("fixed_date", body.fixed_date),
    ):
        if day is not None and day < pickup:
            errors.append(error("DELIVERY_BEFORE_PICKUP", path))
    if ("FIXED_DAY" in body.service_levels or "FIXED_TIME" in body.service_levels) and (
        body.fixed_date is None
    ):
        errors.append(error("FIXED_DATE_REQUIRED", "fixed_date"))
    if "FIXED_TIME" in body.service_levels and body.fixed_time is None:
        errors.append(error("FIXED_DATE_REQUIRED", "fixed_time"))
    for i, level in enumerate(body.service_levels):
        if level not in ctx.service_levels:
            errors.append(error("SERVICE_LEVEL_UNKNOWN", f"service_levels[{i}]", level))

    # goods
    errors.extend(validate_lines(body.lines, ctx))

    # dangerous goods and insurance
    if body.adr is not None:
        if not body.adr.un_numbers:
            errors.append(error("ADR_NEEDS_UN_NUMBERS", "adr.un_numbers"))
        for k, n in enumerate(body.adr.un_numbers):
            if not UN_RE.match(n):
                errors.append(error("ADR_NEEDS_UN_NUMBERS", f"adr.un_numbers[{k}]"))
    if body.insurance_requested and (body.goods_value_eur is None or body.goods_value_eur <= 0):
        errors.append(error("INSURANCE_NEEDS_GOODS_VALUE", "goods_value_eur"))
    return errors


def validate_lines(lines: Sequence[GoodsLine], ctx: ValidationContext) -> list[ErrorItem]:
    """The goods checks of a request; also used by the measures preview (contract 1.6)."""
    errors: list[ErrorItem] = []
    if not lines:
        errors.append(error("LINES_MISSING", "lines"))
    limits = {
        "length_cm": ctx.rule("MAX_LENGTH_CM"),
        "width_cm": ctx.rule("MAX_WIDTH_CM"),
        "height_cm": ctx.rule("MAX_HEIGHT_CM"),
    }
    total = Decimal(0)
    for i, line in enumerate(lines):
        p = f"lines[{i}]"
        if line.quantity < 1:
            errors.append(error("QUANTITY_INVALID", f"{p}.quantity"))
        pack = ctx.packaging.get(line.packaging)
        if pack is None:
            errors.append(error("PACKAGING_UNKNOWN", f"{p}.packaging", line.packaging))
        defaults = {
            "length_cm": pack.length_cm if pack else None,
            "width_cm": pack.width_cm if pack else None,
            "height_cm": pack.max_height_cm if pack else None,
        }
        for name, limit in limits.items():
            value = getattr(line, name)
            if value is None:
                if pack is not None and defaults[name] is None:
                    errors.append(error("DIMENSIONS_REQUIRED", f"{p}.{name}"))
                continue
            if value <= 0:
                errors.append(error("DIMENSION_INVALID", f"{p}.{name}"))
            elif value > limit:
                errors.append(error("DIMENSION_TOO_LARGE", f"{p}.{name}", limit))
            elif name == "height_cm" and pack and pack.max_height_cm and value > pack.max_height_cm:
                errors.append(error("DIMENSION_TOO_LARGE", f"{p}.{name}", pack.max_height_cm))
        weights = [w for w in (line.weight_per_unit_kg, line.total_weight_kg) if w is not None]
        if not weights or any(w <= 0 for w in weights):
            errors.append(error("WEIGHT_INVALID", f"{p}.weight_per_unit_kg"))
        elif line.total_weight_kg is not None:
            total += line.total_weight_kg
        else:
            total += line.weight_per_unit_kg * max(line.quantity, 1)  # type: ignore[operator]
    if total > ctx.rule("TRUCK_MAX_KG"):
        errors.append(error("WEIGHT_TOO_HIGH", "lines", ctx.rule("TRUCK_MAX_KG")))
    return errors
