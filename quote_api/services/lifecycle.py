"""Quote lifecycle: accept, decline, approve, reject, reprice and expire (decision 95).

State machine (the database trigger quote_status_change enforces the same list):
  SHOWN / APPROVED       -> ACCEPTED or DECLINED (customer or guest)
  PENDING_APPROVAL       -> APPROVED (analyst approve) or WITHDRAWN (analyst reject)
  SHOWN, PENDING, APPROVED (open) -> EXPIRED when valid_until < today, checked on read and
                            before every action; -> WITHDRAWN when replaced by a new
                            version (changed request, reprice) or when another option of
                            the same request is accepted
Every change writes quote.quote_event; e-mails go into the outbox in the same
transaction. A change that is not allowed is refused with 409 INVALID_STATE (409
QUOTE_EXPIRED for an expired quote). Rows are locked (SELECT ... FOR UPDATE) so two
clicks at the same moment cannot both win.
Approve: valid_until = approval date + validity_days, but not after the pickup date
(as at issue, decision 81).
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from common.contracts.messages import ActionResult, AuthContext, OptionRef
from pricing_engine import engine, store
from pricing_engine.models import QuoteRequest
from quote_api.errors import ApiError
from quote_api.services import outbox, views

OPEN = ("SHOWN", "PENDING_APPROVAL", "APPROVED")
ACCEPTABLE = ("SHOWN", "APPROVED")
ORIGIN = "quote_api"


def event(
    conn: psycopg.Connection,
    quote_id: str,
    version: int,
    name: str,
    user_id: str | None,
    detail: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        "INSERT INTO quote.quote_event (quote_id, version, event, user_id, detail) "
        "VALUES (%s, %s, %s, %s, %s)",
        (quote_id, version, name, user_id, Jsonb({"origin": ORIGIN, **(detail or {})})),
    )


def expire_due(
    conn: psycopg.Connection,
    today: date,
    *,
    quote_id: str | None = None,
    customer_id: str | None = None,
    rfq_id: int | None = None,
) -> list[tuple[str, int]]:
    """Open quotes whose last valid day is before today become EXPIRED (with an event)."""
    rows = conn.execute(
        """
        UPDATE quote.quote SET status = 'EXPIRED'
        WHERE status IN ('SHOWN', 'PENDING_APPROVAL', 'APPROVED') AND valid_until < %(today)s
          AND (%(q)s::text IS NULL OR quote_id = %(q)s)
          AND (%(c)s::text IS NULL OR customer_id = %(c)s)
          AND (%(r)s::bigint IS NULL OR rfq_id = %(r)s)
        RETURNING quote_id, version, valid_until
        """,
        {"today": today, "q": quote_id, "c": customer_id, "r": rfq_id},
    ).fetchall()
    for q, v, until in rows:
        event(
            conn,
            q,
            v,
            "EXPIRED",
            None,
            {"valid_until": until.isoformat(), "today": today.isoformat()},
        )
    return [(q, v) for q, v, _ in rows]


def _ref(row: dict) -> OptionRef:
    return OptionRef(
        quote_number=row["quote_id"],
        version=row["version"],
        service_level=row["service_level"],
        status=row["status"],
    )


def _refuse(status: str) -> ApiError:
    if status == "EXPIRED":
        return ApiError(409, "QUOTE_EXPIRED")
    return ApiError(409, "INVALID_STATE", detail=status)


def _locked(conn: psycopg.Connection, quote_no: str, today: date) -> dict:
    """The latest version, locked, after the expiry check."""
    row = views.latest(conn, quote_no, for_update=True)
    if row is None:
        raise ApiError(404, "NOT_FOUND")
    if expire_due(conn, today, quote_id=quote_no):
        row = views.latest(conn, quote_no, for_update=True)
    return row


def _set_status(conn: psycopg.Connection, row: dict, status: str, extra: str = "") -> None:
    conn.execute(
        f"UPDATE quote.quote SET status = %s{extra} WHERE quote_id = %s AND version = %s",
        (status, row["quote_id"], row["version"]),
    )


def accept(
    conn: psycopg.Connection, row: dict, option: str, auth: AuthContext, today: date
) -> ActionResult:
    """Accept the option `option` of the request behind `row`; the other options go."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT quote_id, version FROM quote.quote WHERE rfq_id = %s ORDER BY quote_id "
            "FOR UPDATE",
            (row["rfq_id"],),
        )
    expire_due(conn, today, rfq_id=row["rfq_id"])
    options = {
        r["service_level"]: r
        for r in (
            views.latest(conn, o.quote_number) or {}
            for o in [views._ref(row), *views.siblings(conn, row)]
        )
        if r and r["rfq_id"] == row["rfq_id"]
    }
    target = options.get(option)
    if target is None:
        raise ApiError(422, "OPTION_NOT_AVAILABLE", "option")
    if target["status"] not in ACCEPTABLE:
        raise _refuse(target["status"])
    _set_status(conn, target, "ACCEPTED", ", accepted_at = now()")
    event(conn, target["quote_id"], target["version"], "ACCEPTED", auth.user_id, {"option": option})
    withdrawn = []
    for other in options.values():
        if other["quote_id"] != target["quote_id"] and other["status"] in OPEN:
            _set_status(conn, other, "WITHDRAWN")
            event(
                conn,
                other["quote_id"],
                other["version"],
                "WITHDRAWN",
                auth.user_id,
                {"reason": "OTHER_OPTION_ACCEPTED", "accepted": target["quote_id"]},
            )
            withdrawn.append(_ref({**other, "status": "WITHDRAWN"}))
    conn.execute(
        "INSERT INTO quote.quote_outcome (quote_id, version, outcome) VALUES (%s, %s, 'WON') "
        "ON CONFLICT (quote_id) DO NOTHING",
        (target["quote_id"], target["version"]),
    )
    outbox.add(
        conn,
        "QUOTE_ACCEPTED_SALES",
        "SALES",
        "SALES",
        target["quote_id"],
        {
            "version": target["version"],
            "service_level": option,
            "customer_id": target["customer_id"],
            "gross_eur": str(target["gross_amount_eur"]),
            "pickup_date": target["pickup_date"].isoformat(),
        },
    )
    return ActionResult(
        quote_number=target["quote_id"],
        version=target["version"],
        status="ACCEPTED",
        valid_until=target["valid_until"],
        withdrawn=withdrawn,
    )


def decline(
    conn: psycopg.Connection,
    row: dict,
    reason: str,
    text: str | None,
    auth: AuthContext,
    today: date,
) -> ActionResult:
    row = _locked(conn, row["quote_id"], today)
    if row["status"] not in ACCEPTABLE:
        raise _refuse(row["status"])
    _set_status(conn, row, "DECLINED")
    event(
        conn,
        row["quote_id"],
        row["version"],
        "DECLINED",
        auth.user_id,
        {"reason": reason, "text": text},
    )
    conn.execute(
        "INSERT INTO quote.quote_outcome (quote_id, version, outcome, reason, reason_text) "
        "VALUES (%s, %s, 'LOST', %s, %s) ON CONFLICT (quote_id) DO NOTHING",
        (row["quote_id"], row["version"], reason, text),
    )
    return ActionResult(
        quote_number=row["quote_id"],
        version=row["version"],
        status="DECLINED",
        valid_until=row["valid_until"],
    )


def _validity_days(conn: psycopg.Connection) -> int:
    return int(
        conn.execute("SELECT value FROM ref.quote_settings WHERE key = 'validity_days'").fetchone()[
            0
        ]
    )


def approve(
    conn: psycopg.Connection, quote_no: str, auth: AuthContext, today: date, note: str | None
) -> ActionResult:
    row = _locked(conn, quote_no, today)
    if row["status"] != "PENDING_APPROVAL":
        raise _refuse(row["status"])
    until = store.valid_until(today, row["pickup_date"], _validity_days(conn))
    conn.execute(
        "UPDATE quote.quote SET status = 'APPROVED', approved_by = %s, approved_at = now(), "
        "valid_until = %s, shown_at = coalesce(shown_at, now()) "
        "WHERE quote_id = %s AND version = %s",
        (auth.user_id, until, row["quote_id"], row["version"]),
    )
    event(
        conn,
        row["quote_id"],
        row["version"],
        "APPROVED",
        auth.user_id,
        {"note": note, "valid_until": until.isoformat()},
    )
    conn.execute(
        "SELECT ops.resolve_quote_review(%s, %s, %s)",
        (f"{row['quote_id']}/{row['version']}", "APPROVED", auth.user_id),
    )
    outbox.to_requester(
        conn,
        "QUOTE_READY",
        row,
        {
            "version": row["version"],
            "valid_until": until.isoformat(),
            "gross_eur": str(row["gross_amount_eur"]),
        },
    )
    return ActionResult(
        quote_number=row["quote_id"], version=row["version"], status="APPROVED", valid_until=until
    )


def reject(
    conn: psycopg.Connection,
    quote_no: str,
    auth: AuthContext,
    today: date,
    reason: str,
    customer_message: str,
) -> ActionResult:
    row = _locked(conn, quote_no, today)
    if row["status"] != "PENDING_APPROVAL":
        raise _refuse(row["status"])
    _set_status(conn, row, "WITHDRAWN")
    event(
        conn,
        row["quote_id"],
        row["version"],
        "REJECTED",
        auth.user_id,
        {"reason": reason, "customer_message": customer_message},
    )
    conn.execute(
        "SELECT ops.resolve_quote_review(%s, %s, %s)",
        (f"{row['quote_id']}/{row['version']}", f"REJECTED: {reason}"[:500], auth.user_id),
    )
    outbox.to_requester(
        conn,
        "QUOTE_REJECTED",
        row,
        {"version": row["version"], "customer_message": customer_message},
    )
    return ActionResult(
        quote_number=row["quote_id"],
        version=row["version"],
        status="WITHDRAWN",
        valid_until=row["valid_until"],
    )


def reprice(
    conn: psycopg.Connection,
    quote_no: str,
    auth: AuthContext,
    today: date,
    cache: engine.SnapshotCache,
) -> ActionResult:
    """Price the request again with today's reference data: every option of the request
    gets a new version, the old versions are WITHDRAWN (event reason REPLACED)."""
    row = _locked(conn, quote_no, today)
    if row["status"] not in OPEN:
        raise _refuse(row["status"])
    old = {
        r["service_level"]: r
        for r in (
            views.latest(conn, o.quote_number)
            for o in [views._ref(row), *views.siblings(conn, row)]
        )
        if r and r["rfq_id"] == row["rfq_id"]
    }
    request = QuoteRequest.model_validate(row["calc_trace"]["request"]).model_copy(
        update={"request_id": str(uuid.uuid4()), "previous_request_id": row["request_id"]}
    )
    snap = engine.prepare(conn, request, today, cache)
    result = engine.price(request, snap)
    if result.status == "REJECTED_INPUT" or not result.options:
        problems = "; ".join(m.code for m in [*result.errors, *result.unpriced]) or "no price"
        raise ApiError(409, "REPRICE_NOT_POSSIBLE", detail=problems)
    body = {
        "repriced_from": f"{row['quote_id']}/{row['version']}",
        "request": request.model_dump(mode="json"),
    }
    try:
        saved = store.save(conn, request, result, snap, body, user_id=row["user_id"])
    except store.StoreError as exc:
        raise ApiError(409, "INVALID_STATE", detail=exc.code) from None
    for previous in old.values():
        if previous["status"] == "PENDING_APPROVAL":
            conn.execute(
                "SELECT ops.resolve_quote_review(%s, %s, %s)",
                (f"{previous['quote_id']}/{previous['version']}", "REPRICED", auth.user_id),
            )
    new_versions = [
        OptionRef(
            quote_number=q.quote_id,
            version=q.version,
            service_level=q.service_level,
            status=q.status,
        )
        for q in saved.quotes
    ]
    mine = next((q for q in saved.quotes if q.quote_id == row["quote_id"]), saved.quotes[0])
    if any(q.status == "SHOWN" for q in saved.quotes):
        outbox.to_requester(
            conn,
            "QUOTE_READY",
            {**row, "quote_id": mine.quote_id},
            {"version": mine.version, "repriced": True},
        )
    return ActionResult(
        quote_number=mine.quote_id,
        version=mine.version,
        status=mine.status,
        valid_until=mine.valid_until,
        withdrawn=[_ref({**r, "status": "WITHDRAWN"}) for r in old.values()],
        new_versions=new_versions,
    )
