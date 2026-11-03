"""Submitting a freight request over HTTP: idempotency around service.submit (phase 8).

1. replay: the same request_id was answered before
     same body hash (and same customer) -> the stored answer again, HTTP 200 (or the stored
     422), header Idempotent-Replay: true, with the CURRENT status, valid_until and
     allowed actions of each option (after the expiry check); another body -> 409
     REQUEST_ID_REUSED
2. a changed request names replaces_quote_no (or previous_request_id): it must belong to
   the same customer, else 422 REPLACED_QUOTE_UNKNOWN / PREVIOUS_REQUEST_UNKNOWN
3. service.submit (checks, engine, store) inside a savepoint; two identical requests at
   the same moment: the unique index on quote.rfq.request_id lets one win, the other's
   savepoint is rolled back and it reads the winner's stored answer (decision 96)
4. the answer is stored with the request (quote.rfq.response) and "request received" is
   written to the e-mail outbox - all in the request's transaction
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from common.contracts import service
from common.contracts.mapping import to_analyst_view
from common.contracts.messages import QUOTE_NO, AuthContext
from pricing_engine import store
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.errors import ApiError
from quote_api.services import lifecycle, outbox, views

QUOTE_NO_RE = re.compile(QUOTE_NO)


@dataclass
class Answer:
    status: int
    body: dict[str, Any]
    replay: bool = False


def _current(conn: psycopg.Connection, rfq_id: int, response: dict, today: date) -> dict:
    """The stored answer with the CURRENT state of each option: status, valid_until and
    allowed actions after the expiry check; amounts once the price has been shown (e.g.
    approved since). Everything else stays as it was sent."""
    lifecycle.expire_due(conn, today, rfq_id=rfq_id)
    for option in response.get("options") or []:
        if not option.get("quote_number"):
            continue
        row = conn.execute(
            "SELECT status, valid_until, shown_at, net_amount_eur, vat_eur, gross_amount_eur "
            "FROM quote.quote WHERE quote_id = %s AND version = %s",
            (option["quote_number"], option["version"]),
        ).fetchone()
        if row is None:
            continue
        status, until, shown_at, net, vat, gross = row
        option["status"] = status
        option["valid_until"] = until.isoformat()
        option["allowed_actions"] = views.actions(status, until, shown_at is not None, today)
        if shown_at is not None and option.get("gross_eur") is None:
            # stored answers keep the engine's English texts; the router translates them
            lines = views.lines(conn, option["quote_number"], option["version"], "en")
            option["lines"] = [line.model_dump(mode="json") for line in lines]
            option["net_eur"], option["vat_eur"], option["gross_eur"] = (
                f"{net:.2f}",
                f"{vat:.2f}",
                f"{gross:.2f}",
            )
    return response


def _replay(
    conn: psycopg.Connection, request_id: str, data: Any, auth: AuthContext, today: date
) -> Answer | None:
    row = conn.execute(
        "SELECT body_hash, response, response_status, customer_id, rfq_id FROM quote.rfq "
        "WHERE request_id = %s",
        (request_id,),
    ).fetchone()
    if row is None:
        return None
    digest, response, response_status, customer_id, rfq_id = row
    same_owner = customer_id == (auth.customer_id if auth.kind == "CUSTOMER" else None)
    if digest != store.body_hash(data) or not same_owner:
        raise ApiError(409, "REQUEST_ID_REUSED", "request_id", request_id=request_id)
    if response is None:
        return None  # saved before answers were stored (phase 7/8): answered again below
    if response_status == 201:
        return Answer(200, _current(conn, rfq_id, response, today), replay=True)
    return Answer(response_status, response, replay=True)


def _previous(conn: psycopg.Connection, data: dict, auth: AuthContext) -> str | None:
    """Request id replaced by replaces_quote_no; checks ownership of previous_request_id."""
    customer = auth.customer_id if auth.kind == "CUSTOMER" else None
    quote_no = data.get("replaces_quote_no")
    if (
        isinstance(quote_no, str)
        and QUOTE_NO_RE.match(quote_no)
        and not data.get("previous_request_id")
    ):
        row = conn.execute(
            "SELECT r.request_id, q.customer_id FROM quote.quote AS q "
            "JOIN quote.rfq AS r USING (rfq_id) WHERE q.quote_id = %s "
            "ORDER BY q.version DESC LIMIT 1",
            (quote_no,),
        ).fetchone()
        if row is None or customer is None or row[1] != customer:
            raise ApiError(
                422,
                "REPLACED_QUOTE_UNKNOWN",
                "replaces_quote_no",
                request_id=data.get("request_id"),
            )
        return row[0]
    previous = data.get("previous_request_id")
    if isinstance(previous, str) and previous:
        row = conn.execute(
            "SELECT customer_id FROM quote.rfq WHERE request_id = %s", (previous,)
        ).fetchone()
        if row is not None and (customer is None or row[0] != customer):
            raise ApiError(
                422,
                "PREVIOUS_REQUEST_UNKNOWN",
                "previous_request_id",
                request_id=data.get("request_id"),
            )
    return None


def submit(
    conn: psycopg.Connection,
    data: Any,
    auth: AuthContext,
    today: date,
    cache: BuildAwareSnapshotCache,
    language: str = "de",
) -> Answer:
    if auth.kind not in ("CUSTOMER", "GUEST"):
        raise ApiError(403, "FORBIDDEN")
    request_id = data.get("request_id") if isinstance(data, dict) else None
    request_id = request_id if isinstance(request_id, str) and len(request_id) <= 100 else None
    if request_id:
        earlier = _replay(conn, request_id, data, auth, today)
        if earlier is not None:
            return earlier
    previous = _previous(conn, data, auth) if isinstance(data, dict) else None
    try:
        with conn.transaction():
            outcome = service.submit(
                conn, data, auth, today, cache=cache, previous_request_id=previous
            )
            created = outcome.saved is not None and outcome.saved.created
            status = 201 if outcome.http_status == 200 and created else outcome.http_status
            body = outcome.response.model_dump(mode="json")
            if request_id and status in (201, 422):
                analyst = None
                if status == 201 and outcome.result is not None:
                    view = to_analyst_view(outcome.result, outcome.saved, outcome.defaults)
                    analyst = Jsonb(view.model_dump(mode="json"))
                conn.execute(
                    "UPDATE quote.rfq SET response = %s, response_status = %s, analyst_view = %s "
                    "WHERE request_id = %s AND response IS NULL",
                    (Jsonb(body), status, analyst, request_id),
                )
            if created and request_id:
                # e-mails to the requester use the page language (phase 12)
                conn.execute(
                    "UPDATE quote.rfq SET language = %s WHERE request_id = %s",
                    (language if language in ("de", "en") else "de", request_id),
                )
            if created and outcome.saved is not None and outcome.result is not None:
                kind, ref = (
                    ("USER", auth.user_id) if auth.user_id else ("GUEST_REQUEST", request_id)
                )
                outbox.add(
                    conn,
                    "REQUEST_RECEIVED",
                    kind,
                    ref or "",
                    outcome.saved.quotes[0].quote_id if outcome.saved.quotes else None,
                    {
                        "request_id": request_id,
                        "request_status": outcome.saved.request_status,
                        "quotes": [q.quote_id for q in outcome.saved.quotes],
                    },
                )
    except psycopg.errors.UniqueViolation:
        # Lost the race against an identical request: its answer is committed by now.
        earlier = _replay(conn, request_id, data, auth, today) if request_id else None
        if earlier is None:
            raise
        return earlier
    if outcome.saved is not None and not outcome.saved.created and request_id:
        # Saved by an identical request a moment ago (between our check and the store).
        earlier = _replay(conn, request_id, data, auth, today)
        if earlier is not None:
            return earlier
    return Answer(status, body)
