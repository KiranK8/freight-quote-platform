"""Analyst endpoints: the approval queue, full quote details, approve, reject, reprice.

Role ANALYST or ADMIN (401 without login, 403 for customers). Analysts see cost, margin,
history and decision reasons; customers never do.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import psycopg
from fastapi import APIRouter, Body, Depends, Path, Query, Request
from fastapi.responses import JSONResponse

from common.contracts.messages import (
    QUOTE_NO,
    ActionResult,
    AnalystQueue,
    AnalystQuoteDetail,
    AnalystQuoteView,
    AnalystSummary,
    ApproveBody,
    AuthContext,
    RejectBody,
)
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.deps import get_cache, get_clock_today, get_db, get_lang, require_analyst
from quote_api.errors import ApiError
from quote_api.routers.quotes import ERRORS
from quote_api.services import lifecycle, views
from quote_api.services.line_text import Language
from quote_api.services.worktime import working_hours

router = APIRouter(prefix="/api/v1/analyst", tags=["analyst"])
QuoteNo = Path(pattern=QUOTE_NO)


@router.get(
    "/summary",
    response_model=AnalystSummary,
    responses=ERRORS,
    summary="1.6: key figures of the approval queue",
)
def get_summary(
    request: Request,
    auth: AuthContext = Depends(require_analyst),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> AnalystSummary:
    lifecycle.expire_due(conn, today)
    api = request.app.state.settings.api
    s = views.analyst_summary(conn, today, api.time_zone)
    oldest = None
    if s["oldest"] is not None:
        oldest = working_hours(
            s["oldest"], datetime.now(UTC), api.office_start, api.office_end, api.time_zone
        )
    return AnalystSummary(
        waiting=s["waiting"],
        oldest_waiting_working_hours=oldest,
        review_target_hours=Decimal(str(api.review_target_hours)),
        approved_today=s["approved_today"],
        average_margin_pct_waiting=s["avg_margin"],
    )


@router.get("/queue", response_model=AnalystQueue, responses=ERRORS, summary="Quotes to approve")
def get_queue(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100_000),
    auth: AuthContext = Depends(require_analyst),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> AnalystQueue:
    lifecycle.expire_due(conn, today)
    api = request.app.state.settings.api
    now = datetime.now(UTC)

    def waited(created: datetime) -> Decimal:
        return working_hours(created, now, api.office_start, api.office_end, api.time_zone)

    items, total = views.queue(conn, limit, offset, waited)
    return AnalystQueue(
        review_target_hours=Decimal(str(api.review_target_hours)),
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/quotes/{quote_no}", response_model=AnalystQuoteDetail, responses=ERRORS, summary="Quote"
)
def get_analyst_quote(
    request: Request,
    quote_no: str = QuoteNo,
    auth: AuthContext = Depends(require_analyst),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    lang: Language = Depends(get_lang),
) -> AnalystQuoteDetail:
    lifecycle.expire_due(conn, today, quote_id=quote_no)
    row = views.latest(conn, quote_no)
    if row is None:
        raise ApiError(404, "NOT_FOUND")
    return views.analyst_detail(conn, row, today, lang)


@router.get(
    "/requests/{request_id}",
    response_model=AnalystQuoteView,
    responses=ERRORS,
    summary="A request as priced at submission (also requests without a price)",
)
def get_analyst_request(
    request: Request,
    request_id: str = Path(max_length=100),
    auth: AuthContext = Depends(require_analyst),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
) -> JSONResponse:
    row = conn.execute(
        "SELECT analyst_view FROM quote.rfq WHERE request_id = %s", (request_id,)
    ).fetchone()
    if row is None or row[0] is None:
        raise ApiError(404, "NOT_FOUND")
    return JSONResponse(row[0])


@router.post(
    "/quotes/{quote_no}/approve", response_model=ActionResult, responses=ERRORS, summary="Approve"
)
def approve_quote(
    request: Request,
    body: ApproveBody | None = Body(default=None),
    quote_no: str = QuoteNo,
    auth: AuthContext = Depends(require_analyst),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> ActionResult:
    return lifecycle.approve(conn, quote_no, auth, today, body.note if body else None)


@router.post(
    "/quotes/{quote_no}/reject", response_model=ActionResult, responses=ERRORS, summary="Reject"
)
def reject_quote(
    request: Request,
    body: RejectBody,
    quote_no: str = QuoteNo,
    auth: AuthContext = Depends(require_analyst),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> ActionResult:
    return lifecycle.reject(conn, quote_no, auth, today, body.reason, body.customer_message)


@router.post(
    "/quotes/{quote_no}/reprice",
    response_model=ActionResult,
    responses=ERRORS,
    summary="Price the request again with today's reference data",
)
def reprice_quote(
    request: Request,
    quote_no: str = QuoteNo,
    auth: AuthContext = Depends(require_analyst),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    cache: BuildAwareSnapshotCache = Depends(get_cache),
) -> ActionResult:
    return lifecycle.reprice(conn, quote_no, auth, today, cache)
