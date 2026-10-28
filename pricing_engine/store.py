"""Save a priced request: raw request, rfq, quotes, lines, events and review items.

save(conn, request, result) writes everything in ONE transaction as api_user
(docs/pricing_rules.md, "Saving"):
  bronze.raw_rfq_request    the request body exactly as received (+ SHA-256)
  quote.rfq + rfq_line      the request and its goods lines, status PRICED / NEEDS_APPROVAL
  quote.quote + quote_line  one quote per option: id from quote.next_quote_id(), version,
                            issue date, valid until, decision, history figures, trace
  quote.quote_event         SHOWN for quotes shown to the customer
  ops.review_queue          QUOTE items (PENDING_APPROVAL) and RFQ items (not priced)
Idempotent: the same request_id with the same body returns the saved quotes and writes
nothing; the same request_id with another body is refused (REQUEST_ID_REUSED). A changed
request names the request it replaces (previous_request_id): its options become version
2 of the same quote ids, version 1 stays and is marked WITHDRAWN.
Requests with input errors (REJECTED_INPUT, decision 82) are stored too: the raw body in
bronze, a quote.rfq row with the error codes and the header values that pass the table
checks (no goods lines, no quotes); save_rejected() also takes bodies that could not be
read into a QuoteRequest at all.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from pricing_engine.models import QuoteOption, QuoteRequest, QuoteResult
from pricing_engine.reference import ReferenceSnapshot
from pricing_engine.rounding import round_to
from pricing_engine.trace import jsonable

ORIGIN = "pricing_engine"
OPEN_STATUSES = ("DRAFT", "SHOWN", "PENDING_APPROVAL", "APPROVED")


class StoreError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class StoredQuote:
    quote_id: str
    version: int
    service_level: str
    status: str
    public_token: str | None
    valid_until: date | None = None


@dataclass
class StoreResult:
    rfq_id: int | None
    request_status: str
    created: bool  # False: the request was saved before, nothing written
    quotes: list[StoredQuote] = field(default_factory=list)
    review_items: int = 0
    guest_token: str | None = None  # the guest's private link to the whole request (V028)


def body_hash(body: dict[str, Any]) -> str:
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def valid_until(issue: date, pickup: date, validity_days: int) -> date:
    """Issue date + validity days, but not after the pickup date."""
    return min(issue + timedelta(days=validity_days), max(pickup, issue))


def _existing(conn: psycopg.Connection, rfq_id: int) -> list[StoredQuote]:
    rows = conn.execute(
        "SELECT quote_id, version, service_level, status, public_token, valid_until "
        "FROM quote.quote WHERE rfq_id = %s ORDER BY quote_id, version",
        (rfq_id,),
    ).fetchall()
    return [StoredQuote(*r) for r in rows]


def _review(conn: psycopg.Connection, entity: str, entity_id: str, code: str, detail: dict) -> int:
    # Plain INSERT: api_user may not read the queue (ON CONFLICT would need that), and the
    # quote or request id is new, so (entity, entity_id, reason_code) cannot exist yet.
    conn.execute(
        "INSERT INTO ops.review_queue (entity, entity_id, reason_code, detail) "
        "VALUES (%s, %s, %s, %s)",
        (entity, entity_id, code, Jsonb({"origin": ORIGIN, **detail})),
    )
    return 1


def save(
    conn: psycopg.Connection,
    request: QuoteRequest,
    result: QuoteResult,
    snap: ReferenceSnapshot | None = None,
    body: dict[str, Any] | None = None,
    user_id: str | None = None,
) -> StoreResult:
    """Write the request and its quotes in one transaction (see module docstring).
    user_id: the logged-in web user (quote API, phase 9), stored in quote.rfq.user_id."""
    body = body if body is not None else request.model_dump(mode="json")
    digest = body_hash(body)
    if result.status == "REJECTED_INPUT":
        return save_rejected(conn, body, result.errors)
    with conn.transaction():
        earlier = _saved_before(conn, request.request_id, digest)
        if earlier is not None:
            return earlier

        previous_rfq = None
        if request.previous_request_id:
            prev = conn.execute(
                "SELECT rfq_id FROM quote.rfq WHERE request_id = %s",
                (request.previous_request_id,),
            ).fetchone()
            if prev is None:
                raise StoreError(
                    "PREVIOUS_REQUEST_UNKNOWN",
                    f"request {request.previous_request_id} to be replaced does not exist",
                )
            previous_rfq = prev[0]

        _insert_raw(conn, request.request_id, request.is_guest, body, digest)
        rfq_id = _insert_rfq(conn, request, result, digest, previous_rfq, user_id)
        _insert_lines(conn, rfq_id, request)
        guest_token = secrets.token_urlsafe(32) if request.is_guest else None
        if guest_token:
            conn.execute(
                "UPDATE quote.rfq SET guest_token = %s WHERE rfq_id = %s", (guest_token, rfq_id)
            )

        stored: list[StoredQuote] = []
        reviews = 0
        trace = jsonable(result.trace)
        issue = date.fromisoformat(result.trace["today"])
        days = int(dict(snap.settings)["validity_days"]) if snap else _validity_days(conn)
        until = valid_until(issue, result.price_date, days)
        previous = _previous_quotes(conn, previous_rfq) if previous_rfq else {}
        for option in result.options:
            quote_id, version = None, 1
            if option.service_level in previous:
                quote_id, old_version, old_status = previous[option.service_level]
                if old_status not in OPEN_STATUSES:
                    raise StoreError(
                        "QUOTE_CLOSED",
                        f"{quote_id} version {old_version} is {old_status}; it cannot be changed",
                    )
                version = old_version + 1
                conn.execute(
                    "UPDATE quote.quote SET status = 'WITHDRAWN' "
                    "WHERE quote_id = %s AND version = %s",
                    (quote_id, old_version),
                )
                conn.execute(
                    "INSERT INTO quote.quote_event (quote_id, version, event, user_id, detail) "
                    "VALUES (%s, %s, 'WITHDRAWN', %s, %s)",
                    (
                        quote_id,
                        old_version,
                        user_id,
                        Jsonb({"origin": ORIGIN, "reason": "REPLACED", "new_version": version}),
                    ),
                )
            if quote_id is None:
                quote_id = conn.execute("SELECT quote.next_quote_id()").fetchone()[0]
            token = secrets.token_urlsafe(32) if request.is_guest else None
            _insert_quote(
                conn, quote_id, version, rfq_id, option, result, issue, until, token, trace
            )
            if option.decision.status == "SHOWN":
                conn.execute(
                    "INSERT INTO quote.quote_event (quote_id, version, event, detail) "
                    "VALUES (%s, %s, 'SHOWN', %s)",
                    (quote_id, version, Jsonb({"origin": ORIGIN})),
                )
            else:
                reviews += _review(
                    conn,
                    "QUOTE",
                    f"{quote_id}/{version}",
                    "PENDING_APPROVAL",
                    {
                        "request_id": request.request_id,
                        "service_level": option.service_level,
                        "gross_eur": str(option.gross_total),
                        "reasons": [r.model_dump() for r in option.decision.reasons],
                    },
                )
            stored.append(
                StoredQuote(
                    quote_id,
                    version,
                    option.service_level,
                    option.decision.status,
                    token,
                    until,
                )
            )
        by_code: dict[str, list[str]] = {}
        for reason in result.unpriced:
            by_code.setdefault(reason.code, []).append(reason.message)
        for code, messages in by_code.items():
            reviews += _review(
                conn,
                "RFQ",
                str(rfq_id),
                code,
                {"request_id": request.request_id, "messages": messages},
            )
    return StoreResult(
        rfq_id,
        _rfq_status(result),
        created=True,
        quotes=stored,
        review_items=reviews,
        guest_token=guest_token,
    )


def _saved_before(conn: psycopg.Connection, request_id: str, digest: str) -> StoreResult | None:
    """The saved request with this id, or None; the same id with another body is refused."""
    row = conn.execute(
        "SELECT rfq_id, body_hash, status, guest_token FROM quote.rfq WHERE request_id = %s",
        (request_id,),
    ).fetchone()
    if row is None:
        return None
    if row[1] != digest:
        raise StoreError(
            "REQUEST_ID_REUSED", f"request {request_id} was saved before with other content"
        )
    return StoreResult(
        row[0], row[2], created=False, quotes=_existing(conn, row[0]), guest_token=row[3]
    )


def _insert_raw(
    conn: psycopg.Connection, request_id: str, is_guest: bool, body: Any, digest: str
) -> None:
    conn.execute(
        "INSERT INTO bronze.raw_rfq_request (request_id, received_at, is_guest, body, "
        "file_hash, raw_payload) VALUES (%s, now()::text, %s, %s, %s, %s)",
        (request_id, str(is_guest).lower(), Jsonb(body), digest, Jsonb(body)),
    )


# --- rejected requests ---------------------------------------------------------------------

_CODE = re.compile(r"[A-Z][A-Z0-9_]*\Z")


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _flag(value: Any) -> bool:
    return value if isinstance(value, bool) else False


def _country(address: Any) -> str:
    value = address.get("country") if isinstance(address, dict) else None
    return value if isinstance(value, str) and re.match(r"[A-Z]{2}\Z", value) else "DE"


def _plz(address: Any) -> str | None:
    value = address.get("plz") if isinstance(address, dict) else None
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not re.match(r"[A-Z0-9 -]{2,10}\Z", value):
        return None
    if _country(address) == "DE" and not re.match(r"[0-9]{5}\Z", value):
        return None
    return value


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _amount(value: Any) -> Decimal | None:
    try:
        amount = Decimal(str(value)) if isinstance(value, int | float | str) else None
    except InvalidOperation:
        return None
    return amount if amount is not None and amount.is_finite() and amount >= 0 else None


def save_rejected(
    conn: psycopg.Connection,
    body: Any,
    errors: Sequence[Any],
    customer_no: str | None = None,
) -> StoreResult:
    """Store a request with input errors: raw body, rfq header with its error codes.

    The body may be anything that arrived (also JSON that is no valid request). Only header
    values that pass the table checks are copied; the full body stays in bronze. A body
    without a usable request_id gets "NO-ID-" + the start of its SHA-256. Bodies in the
    contract format (common.contracts, phase 8) are read as well; their customer comes
    from the login (customer_no), never from the body. errors: engine messages or
    contract error items (anything with code and message or message_en).
    """
    data = body if isinstance(body, dict) else {}
    digest = body_hash(body if isinstance(body, dict) else {"body": body})
    request_id = _text(data.get("request_id"))
    if request_id is None or len(request_id) > 100:
        request_id = f"NO-ID-{digest[:16]}"
    guest = data.get("guest") if isinstance(data.get("guest"), dict) else {}
    email = _text(guest.get("email"))
    if email is not None and not re.match(r"[^@\s]+@[^@\s]+\Z", email):
        email = None
    levels = data.get("service_levels")
    levels = (
        [x for x in levels if isinstance(x, str) and _CODE.match(x)]
        if isinstance(levels, list)
        else []
    )
    levels = levels or ["STANDARD"]
    pickup = data.get("pickup") if isinstance(data.get("pickup"), dict) else {}
    delivery = data.get("delivery") if isinstance(data.get("delivery"), dict) else {}
    acc = data.get("accessorials", data.get("extras"))
    acc = acc if isinstance(acc, dict) else {}
    adr = data.get("adr") if isinstance(data.get("adr"), dict) else {}
    goods_value = _amount(data.get("goods_value_eur"))
    insurance = data.get("insurance", data.get("insurance_requested"))
    lines = data.get("lines") if isinstance(data.get("lines"), list) else []
    un_numbers = sorted(
        {
            n
            for source in [*lines, adr]
            if isinstance(source, dict) and isinstance(source.get("un_numbers"), list)
            for n in source["un_numbers"]
            if isinstance(n, str) and re.match(r"[0-9]{4}\Z", n)
        }
    )
    error_list = [_error_dict(e) for e in errors] or [
        {"code": "REQUEST_INVALID", "message": "request could not be read", "step": 1}
    ]
    with conn.transaction():
        earlier = _saved_before(conn, request_id, digest)
        if earlier is not None:
            return earlier
        customer = customer_no or _text(data.get("customer_no"))
        _insert_raw(conn, request_id, customer is None, body, digest)
        rfq_id = conn.execute(
            """
            INSERT INTO quote.rfq (
                request_id, customer_id, guest_company, guest_email, customer_reference,
                pickup_plz, pickup_city, pickup_country, pickup_date, delivery_plz,
                delivery_city, delivery_country, service_level, requested_service_levels,
                goods_value_eur, insurance_requested, adr, adr_un_numbers,
                temperature_controlled, tail_lift_pickup, tail_lift_delivery, avis,
                pallet_exchange, dedicated_truck, notes, status, body_hash, input_errors)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, 'REJECTED_INPUT', %s, %s)
            RETURNING rfq_id
            """,
            (
                request_id,
                customer,
                _text(guest.get("company")),
                email,
                _text(data.get("customer_reference")),
                _plz(pickup),
                _text(pickup.get("city")),
                _country(pickup),
                _date(data.get("pickup_date", pickup.get("date"))),
                _plz(delivery),
                _text(delivery.get("city")),
                _country(delivery),
                levels[0],
                levels,
                goods_value,
                _flag(insurance) and goods_value is not None,
                bool(un_numbers),
                un_numbers or None,
                _flag(data.get("temperature_controlled")),
                _flag(acc.get("tail_lift_pickup")),
                _flag(acc.get("tail_lift_delivery")),
                _flag(acc.get("avis")),
                _flag(acc.get("pallet_exchange")),
                _flag(data.get("dedicated_truck")),
                _text(data.get("notes")),
                digest,
                Jsonb(error_list),
            ),
        ).fetchone()[0]
    return StoreResult(rfq_id, "REJECTED_INPUT", created=True)


def _error_dict(e: Any) -> dict[str, Any]:
    """An engine message or a contract error item as {code, message, field, ...}."""
    data = e.model_dump() if hasattr(e, "model_dump") else dict(e)
    data.setdefault("message", data.get("message_en"))
    return data


def request_for_token(conn: psycopg.Connection, token: str) -> int | None:
    """The guest request (rfq_id) behind its private link (V028); None for any other token."""
    if not isinstance(token, str) or len(token) < 32:
        return None
    row = conn.execute("SELECT rfq_id FROM quote.rfq WHERE guest_token = %s", (token,)).fetchone()
    return row[0] if row else None


def quote_for_token(conn: psycopg.Connection, token: str) -> tuple[str, int] | None:
    """The guest quote (id, version) behind a private link; None for any other token.
    Withdrawn versions are not reachable."""
    if not isinstance(token, str) or len(token) < 32:
        return None
    row = conn.execute(
        "SELECT quote_id, version FROM quote.quote WHERE public_token = %s "
        "AND status <> 'WITHDRAWN'",
        (token,),
    ).fetchone()
    return (row[0], row[1]) if row else None


def _rfq_status(result: QuoteResult) -> str:
    return "PRICED" if result.options else "NEEDS_APPROVAL"


def _validity_days(conn: psycopg.Connection) -> int:
    row = conn.execute(
        "SELECT value FROM ref.quote_settings WHERE key = 'validity_days'"
    ).fetchone()
    return int(row[0])


def _previous_quotes(conn: psycopg.Connection, rfq_id: int) -> dict[str, tuple[str, int, str]]:
    """Latest version of each quote of the replaced request, by service level."""
    rows = conn.execute(
        "SELECT DISTINCT ON (quote_id) service_level, quote_id, version, status "
        "FROM quote.quote WHERE rfq_id = %s ORDER BY quote_id, version DESC",
        (rfq_id,),
    ).fetchall()
    return {r[0]: (r[1], r[2], r[3]) for r in rows}


def _insert_rfq(
    conn: psycopg.Connection,
    request: QuoteRequest,
    result: QuoteResult,
    digest: str,
    previous_rfq: int | None,
    user_id: str | None = None,
) -> int:
    acc = request.accessorials
    un_numbers = sorted({n for line in request.lines for n in line.un_numbers}) or None
    return conn.execute(
        """
        INSERT INTO quote.rfq (
            request_id, customer_id, guest_company, guest_email, guest_phone,
            customer_reference, pickup_company, pickup_street, pickup_plz, pickup_city,
            pickup_country, pickup_date, delivery_company, delivery_street, delivery_plz,
            delivery_city, delivery_country, service_level, requested_service_levels,
            goods_value_eur, insurance_requested, adr, adr_un_numbers, temperature_controlled,
            tail_lift_pickup, tail_lift_delivery, avis, pallet_exchange, dedicated_truck,
            notes, status, previous_rfq_id, body_hash, pickup_window, delivery_date, user_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING rfq_id
        """,
        (
            request.request_id,
            request.customer_no,
            request.guest.company if request.guest else None,
            request.guest.email if request.guest else None,
            request.guest.phone if request.guest else None,
            request.customer_reference,
            request.pickup.company,
            request.pickup.street,
            request.pickup.plz,
            request.pickup.city,
            request.pickup.country,
            request.pickup_date,
            request.delivery.company,
            request.delivery.street,
            request.delivery.plz,
            request.delivery.city,
            request.delivery.country,
            request.service_levels[0],
            list(request.service_levels),
            request.goods_value_eur,
            request.insurance,
            request.is_adr,
            un_numbers,
            request.temperature_controlled,
            acc.tail_lift_pickup,
            acc.tail_lift_delivery,
            acc.avis,
            acc.pallet_exchange,
            request.dedicated_truck,
            request.notes,
            _rfq_status(result),
            previous_rfq,
            digest,
            request.pickup_window,
            request.delivery_date,
            user_id,
        ),
    ).fetchone()[0]


def _insert_lines(conn: psycopg.Connection, rfq_id: int, request: QuoteRequest) -> None:
    for no, line in enumerate(request.lines, start=1):
        conn.execute(
            "INSERT INTO quote.rfq_line (rfq_id, line_no, quantity, packaging_code, description, "
            "length_cm, width_cm, height_cm, weight_per_unit_kg, total_weight_kg, stackable, "
            "adr_class) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                rfq_id,
                no,
                line.quantity,
                line.packaging_code,
                line.description,
                line.length_cm,
                line.width_cm,
                line.height_cm,
                line.weight_per_unit_kg,
                line.line_weight_kg,
                line.stackable,
                line.adr_class,
            ),
        )


def _insert_quote(
    conn: psycopg.Connection,
    quote_id: str,
    version: int,
    rfq_id: int,
    o: QuoteOption,
    result: QuoteResult,
    issue: date,
    until: date,
    token: str | None,
    trace: dict,
) -> None:
    m = result.measures
    assert m is not None
    h = o.history
    margin = None
    if o.margin_pct is not None and -100 <= o.margin_pct <= 100:
        margin = round_to(o.margin_pct, 2)
    conn.execute(
        """
        INSERT INTO quote.quote (
            quote_id, version, rfq_id, customer_id, contract_id, tariff_id, service_type,
            service_level, price_date, issue_date, valid_until, actual_weight_kg, volume_m3,
            ldm, chargeable_weight_kg, distance_km, zone, net_amount_eur, discount_eur,
            vat_eur, gross_amount_eur, cost_estimate_eur, margin_pct, base_per_100kg, hist_n,
            hist_p10, hist_median, hist_p90, hist_check, price_source, status,
            decision_reasons, shown_at, public_token, engine_version, calc_trace)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                CASE WHEN %s THEN now() END, %s, %s, %s)
        """,
        (
            quote_id,
            version,
            rfq_id,
            o.customer_no,
            o.contract_id,
            o.tariff_id,
            o.service_type,
            o.service_level,
            result.price_date,
            issue,
            until,
            m.actual_kg,
            m.volume_m3,
            m.ldm if m.ldm > 0 else None,
            m.chargeable_kg,
            o.road_km,
            str(o.zone),
            o.net_total,
            o.discount,
            o.vat,
            o.gross_total,
            o.cost.total,
            margin,
            None if o.base_per_100kg is None else round_to(o.base_per_100kg, 4),
            h.n,
            h.p10,
            h.median,
            h.p90,
            h.verdict,
            o.price_source,
            o.decision.status,
            Jsonb([r.model_dump() for r in o.decision.reasons]),
            o.decision.status == "SHOWN",
            token,
            result.engine_version,
            Jsonb(trace),
        ),
    )
    for no, line in enumerate(o.lines, start=1):
        conn.execute(
            "INSERT INTO quote.quote_line (quote_id, version, line_no, charge_code, description, "
            "basis, rate, quantity, unit, amount_eur, source_rule_id, source_tariff_line_id, "
            "vat_rate) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                quote_id,
                version,
                no,
                line.charge_code,
                line.description,
                line.basis,
                line.rate,
                line.quantity,
                line.unit,
                line.amount,
                line.source_rule_id,
                line.source_tariff_line_id,
                line.vat_rate,
            ),
        )
