"""One submission from body to answer - what the quote API (phase 9) will call.

submit(conn, data, auth, today):
  1. structure check (parse_body)                 -> errors: stored as rejected, ErrorResponse
  2. business check with the clock "today"        -> errors: stored as rejected, ErrorResponse
  3. body + login -> engine request (+ defaults)
  4. snapshot of the pickup date, price           -> input errors: stored, ErrorResponse
  5. store.save (idempotent by request id)        -> same id, other body: ErrorResponse 409
  6. QuoteResponse (customer, guest) or AnalystQuoteView (analyst)
Everything runs on the given connection; the caller decides about commit or rollback.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import psycopg

from common.contracts.mapping import (
    engine_errors,
    error_response,
    to_analyst_view,
    to_engine_request,
    to_quote_response,
)
from common.contracts.messages import (
    AnalystQuoteView,
    AuthContext,
    DefaultApplied,
    ErrorResponse,
    QuoteResponse,
)
from common.contracts.validation import (
    Located,
    ValidationContext,
    context_from_snapshot,
    error,
    parse_body,
    validate_body,
)
from pricing_engine import engine, geo, store
from pricing_engine.models import QuoteResult
from pricing_engine.reference import ReferenceSnapshot
from pricing_engine.store import StoreResult

CACHE = engine.SnapshotCache()


@dataclass
class Outcome:
    http_status: int  # what phase 9 answers: 200, 422 (input errors), 409 (id reused)
    response: QuoteResponse | AnalystQuoteView | ErrorResponse
    result: QuoteResult | None = None
    saved: StoreResult | None = None
    defaults: list[DefaultApplied] = field(default_factory=list)


def db_locate(conn: psycopg.Connection):
    repo = geo.DbGeoRepository(conn)

    def locate(plz: str) -> Located:
        try:
            info = geo.lookup_plz(repo, plz)
        except geo.InvalidPostcode:
            return Located(False, code="POSTCODE_INVALID")
        except geo.UnknownPostcode:
            return Located(False, code="POSTCODE_UNKNOWN")
        return Located(True, state=info.state)

    return locate


def validation_context(
    conn: psycopg.Connection, today: date, cache: engine.SnapshotCache | None = None
) -> ValidationContext:
    snap = (cache or CACHE).get(conn, today, today)
    return context_from_snapshot(snap, today, db_locate(conn))


def _customer(auth: AuthContext) -> str | None:
    return auth.customer_id if auth.kind in ("CUSTOMER", "ANALYST") else None


def submit(
    conn: psycopg.Connection,
    data: Any,
    auth: AuthContext,
    today: date | None = None,
    adjust: Callable[[ReferenceSnapshot], ReferenceSnapshot] | None = None,
    cache: engine.SnapshotCache | None = None,
    previous_request_id: str | None = None,
) -> Outcome:
    """adjust: test-only hook that changes the pricing snapshot (mutation check, phase 8).
    cache: the API's snapshot cache (default: this module's). previous_request_id: the
    request a body with replaces_quote_no replaces (resolved by the API, phase 9)."""
    today = today or date.today()
    cache = cache or CACHE
    request_id = data.get("request_id") if isinstance(data, dict) else None
    body, errors = parse_body(data)
    if body is not None:
        errors = validate_body(body, auth, validation_context(conn, today, cache))
    if errors:
        try:
            store.save_rejected(conn, data, errors, customer_no=_customer(auth))
        except store.StoreError as exc:
            return Outcome(409, error_response([error(exc.code, "request_id")], request_id))
        return Outcome(422, error_response(errors, request_id))
    assert body is not None
    request, defaults = to_engine_request(body, auth, validation_context(conn, today, cache))
    if previous_request_id:
        request = request.model_copy(update={"previous_request_id": previous_request_id})
    snap = engine.prepare(conn, request, today, cache)
    if adjust is not None:
        snap = adjust(snap)
    result = engine.price(request, snap)
    try:
        saved = store.save(conn, request, result, snap, data, user_id=auth.user_id)
    except store.StoreError as exc:
        if exc.code == "PREVIOUS_REQUEST_UNKNOWN":
            field_path = "replaces_quote_no" if previous_request_id else "previous_request_id"
            return Outcome(422, error_response([error(exc.code, field_path)], request_id), result)
        field_path = "replaces_quote_no" if exc.code == "QUOTE_CLOSED" else "request_id"
        return Outcome(409, error_response([error(exc.code, field_path)], request_id), result)
    if result.status == "REJECTED_INPUT":
        return Outcome(422, error_response(engine_errors(result.errors), request_id), result, saved)
    if auth.kind == "ANALYST":
        return Outcome(200, to_analyst_view(result, saved, defaults), result, saved, defaults)
    return Outcome(200, to_quote_response(result, saved, defaults), result, saved, defaults)
