"""Mapping between the contract (common.contracts.messages) and the pricing engine.

to_engine_request(body, auth, context)   body + login -> engine QuoteRequest, with the
                                         packaging defaults it filled in (recorded)
to_quote_response(result, saved)         engine result + saved quotes -> customer answer
to_analyst_view(result, saved)           the same with cost, margin, history, reasons
engine_errors(messages)                  engine input errors -> contract error items
error_response(errors)                   the error answer

Customer answers never carry cost, margin, history figures or decision reason codes;
quotes waiting for approval show no amounts, only "Your price is being checked".
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from common.contracts.errors import CUSTOMER_WARNINGS, MESSAGES, texts
from common.contracts.messages import (
    AnalystHistory,
    AnalystOption,
    AnalystQuoteView,
    AuthContext,
    DefaultApplied,
    ErrorItem,
    ErrorResponse,
    Line,
    Option,
    QuoteRequestBody,
    QuoteResponse,
    Text,
)
from common.contracts.validation import ValidationContext, error
from pricing_engine.models import EngineMessage, QuoteRequest, QuoteResult
from pricing_engine.rounding import round_to
from pricing_engine.store import StoreResult
from pricing_engine.trace import explain

GUEST_LINK = "/guest/{token}"  # the private guest page of a request (1.5, decision 123)
OPTION_LINK = "/quote/{token}"  # older per-option guest links (still valid, lead to the request)


def _fmt(value: Decimal) -> str:
    return f"{Decimal(value).normalize():f}"


def to_engine_request(
    body: QuoteRequestBody, auth: AuthContext, ctx: ValidationContext
) -> tuple[QuoteRequest, list[DefaultApplied]]:
    """The engine request; the customer comes from the login, never from the body."""
    defaults: list[DefaultApplied] = []
    lines = []
    for i, line in enumerate(body.lines):
        pack = ctx.packaging[line.packaging]
        values = {}
        for name, default in (
            ("length_cm", pack.length_cm),
            ("width_cm", pack.width_cm),
            ("height_cm", pack.max_height_cm),
        ):
            value = getattr(line, name)
            if value is None:
                value = default
                defaults.append(
                    DefaultApplied(
                        field=f"lines[{i}].{name}",
                        value=_fmt(default),
                        source=f"packaging {pack.code}",
                    )
                )
            values[name] = value
        stackable = line.stackable
        if stackable is None:
            stackable = pack.default_stackable
            defaults.append(
                DefaultApplied(
                    field=f"lines[{i}].stackable",
                    value=str(stackable).lower(),
                    source=f"packaging {pack.code}",
                )
            )
        lines.append(
            {
                "quantity": line.quantity,
                "packaging_code": line.packaging,
                "description": line.description,
                **values,
                "weight_per_unit_kg": line.weight_per_unit_kg,
                "total_weight_kg": line.total_weight_kg,
                "stackable": stackable,
                # dangerous goods are declared per request; the engine reads them per line
                "un_numbers": list(body.adr.un_numbers) if body.adr and i == 0 else [],
            }
        )
    customer = auth.customer_id if auth.kind in ("CUSTOMER", "ANALYST") else None
    guest = None
    if auth.kind == "GUEST" and body.guest is not None:
        guest = {
            "email": body.guest.email,
            "company": body.guest.company,
            "phone": body.guest.phone,
        }
    notes = body.notes
    if body.fixed_date and "FIXED_TIME" in body.service_levels and body.fixed_time:
        extra = f"Fixtermin {body.fixed_date:%d.%m.%Y} {body.fixed_time}"
        notes = f"{notes}\n{extra}" if notes else extra
    delivery_date = body.fixed_date or body.delivery.date or body.delivery.deadline
    request = QuoteRequest.model_validate(
        {
            "request_id": str(body.request_id),
            "previous_request_id": str(body.previous_request_id)
            if body.previous_request_id
            else None,
            "customer_no": customer,
            "guest": guest,
            "customer_reference": body.customer_reference,
            "pickup": {
                "plz": body.pickup.plz.strip(),
                "country": body.pickup.country,
                "city": body.pickup.city,
                "company": body.pickup.company,
                "street": body.pickup.street,
            },
            "delivery": {
                "plz": body.delivery.plz.strip(),
                "country": body.delivery.country,
                "city": body.delivery.city,
                "company": body.delivery.company,
                "street": body.delivery.street,
            },
            "pickup_date": body.pickup.date,
            "service_levels": list(dict.fromkeys(["STANDARD", *body.service_levels])),
            "lines": lines,
            "accessorials": body.extras.model_dump(),
            "goods_value_eur": body.goods_value_eur,
            "insurance": body.insurance_requested,
            "dedicated_truck": body.dedicated_truck,
            "temperature_controlled": body.temperature_controlled,
            "notes": notes,
            "pickup_window": body.pickup.time_window,
            "delivery_date": delivery_date,
        }
    )
    return request, defaults


ENGINE_FIELDS = {
    "pickup_date": "pickup.date",
    "customer_no": None,
    "service_levels": "service_levels",
}


def _engine_field(name: str | None) -> str | None:
    """lines.1.length_cm (engine, 1-based) -> lines[0].length_cm (contract)."""
    if not name:
        return None
    if name in ENGINE_FIELDS:
        return ENGINE_FIELDS[name]
    parts = name.split(".")
    if parts[0] == "lines" and len(parts) > 1 and parts[1].isdigit():
        rest = ".".join(parts[2:])
        if rest == "packaging_code":
            rest = "packaging"
        return f"lines[{int(parts[1]) - 1}]" + (f".{rest}" if rest else "")
    if name == "pickup.plz":
        return "pickup.plz"
    return name


def engine_errors(messages: Sequence[EngineMessage]) -> list[ErrorItem]:
    out = []
    for m in messages:
        item = error(m.code, _engine_field(m.field))
        if item.message_en == texts("FIELD_INVALID")[1]:  # code without catalogue text
            item = ErrorItem(
                field=item.field, code=m.code, message_de=m.message, message_en=m.message
            )
        out.append(item)
    return out


def error_response(errors: Sequence[ErrorItem], request_id: str | None = None) -> ErrorResponse:
    return ErrorResponse(request_id=request_id, errors=list(errors))


def _text(code: str) -> Text:
    de, en = texts(code, catalogue=MESSAGES)
    return Text(code=code, message_de=de, message_en=en)


def _lines(option) -> list[Line]:
    return [
        Line(
            charge_code=x.charge_code,
            description=x.description,
            basis=x.basis,
            rate=x.rate,
            quantity=x.quantity,
            unit=x.unit,
            amount=x.amount,
            vat_rate=x.vat_rate,
        )
        for x in option.lines
    ]


def _option(o, saved: StoreResult | None) -> dict:
    stored = None
    if saved is not None:
        stored = next((q for q in saved.quotes if q.service_level == o.service_level), None)
    shown = o.decision.status == "SHOWN"
    token = saved.guest_token if saved is not None else None
    return {
        "quote_number": stored.quote_id if stored else None,
        "version": stored.version if stored else None,
        "service_level": o.service_level,
        "status": o.decision.status,
        "valid_until": stored.valid_until if stored else None,
        "lines": _lines(o) if shown else [],
        "net_eur": o.net_total if shown else None,
        "vat_eur": o.vat if shown else None,
        "gross_eur": o.gross_total if shown else None,
        "guest_link": GUEST_LINK.format(token=token) if token else None,
        "allowed_actions": ["ACCEPT", "DECLINE"] if shown else [],
    }


def _messages(result: QuoteResult, defaults: Sequence[DefaultApplied]) -> list[Text]:
    out = []
    if not result.options:
        out.append(_text("REQUEST_IN_REVIEW"))
    if any(o.decision.status == "SHOWN" for o in result.options):
        out.append(_text("PRICE_SHOWN"))
    if any(o.decision.status != "SHOWN" for o in result.options):
        out.append(_text("PRICE_IN_REVIEW"))
    if defaults:
        out.append(_text("DEFAULTS_APPLIED"))
    return out


def _warnings(result: QuoteResult, analyst: bool = False) -> list[Text]:
    out, seen = [], set()
    for w in [*result.warnings, *(x for o in result.options for x in o.warnings)]:
        if w.code in seen or (not analyst and w.code not in CUSTOMER_WARNINGS):
            continue
        seen.add(w.code)
        if w.code in MESSAGES:
            out.append(_text(w.code))
        else:
            out.append(Text(code=w.code, message_de=w.message, message_en=w.message))
    return out


def to_quote_response(
    result: QuoteResult,
    saved: StoreResult | None = None,
    defaults: Sequence[DefaultApplied] = (),
) -> QuoteResponse:
    """The customer or guest answer (no cost, margin, history or reason codes)."""
    return QuoteResponse(
        request_id=result.request_id,
        request_status="PRICED" if result.options else "NEEDS_APPROVAL",
        price_date=result.price_date,
        options=[Option(**_option(o, saved)) for o in result.options],
        guest_link=GUEST_LINK.format(token=saved.guest_token)
        if saved is not None and saved.guest_token
        else None,
        defaults_applied=list(defaults),
        warnings=_warnings(result),
        messages=_messages(result, defaults),
    )


def _reason(m: EngineMessage) -> Text:
    return Text(code=m.code, message_de=m.message, message_en=m.message)


def to_analyst_view(
    result: QuoteResult,
    saved: StoreResult | None = None,
    defaults: Sequence[DefaultApplied] = (),
) -> AnalystQuoteView:
    """Everything the customer sees, plus the figures behind each decision."""
    options = []
    for o in result.options:
        base = _option(o, saved)
        base.update(lines=_lines(o), net_eur=o.net_total, vat_eur=o.vat, gross_eur=o.gross_total)
        h = o.history
        options.append(
            AnalystOption(
                **base,
                service_type=o.service_type,
                vehicle=o.vehicle,
                price_source=o.price_source,
                contract_id=o.contract_id,
                tariff_id=o.tariff_id,
                zone=o.zone,
                road_km=o.road_km,
                cost_eur=o.cost.total,
                margin_pct=None if o.margin_pct is None else round_to(o.margin_pct, 4),
                history=AnalystHistory(
                    verdict=h.verdict,
                    scope=h.scope,
                    compared=h.compared,
                    band_code=h.band_code,
                    value=None if h.value is None else round_to(h.value, 4),
                    n=h.n,
                    p10=h.p10,
                    median=h.median,
                    p90=h.p90,
                ),
                decision_reasons=[_reason(r) for r in o.decision.reasons],
            )
        )
    customer = result.trace.get("request", {}).get("customer_no")
    return AnalystQuoteView(
        request_id=result.request_id,
        request_status="PRICED" if result.options else "NEEDS_APPROVAL",
        customer_id=customer,
        price_date=result.price_date,
        options=options,
        unpriced_reasons=[_reason(r) for r in result.unpriced],
        defaults_applied=list(defaults),
        warnings=_warnings(result, analyst=True),
        trace_summary=explain(result.trace),
    )
