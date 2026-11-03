"""Customer endpoints: submit a request, list and read quotes, accept or decline.

Only HTTP here (paths, status codes, who may call); the work is done in services.
A customer sees only quotes of their own customer number; any other quote number gives
404 (not 403), so nobody can find out which quote numbers exist.
"""

from __future__ import annotations

from typing import Any, Literal

import psycopg
from fastapi import APIRouter, Body, Depends, Path, Query, Request
from fastapi.responses import JSONResponse, Response

from common.contracts.messages import (
    QUOTE_NO,
    AcceptBody,
    ActionResult,
    AuthContext,
    DeclineBody,
    ErrorResponse,
    QuoteDetail,
    QuoteList,
    QuoteRequestBody,
    QuoteResponse,
    QuoteStatus,
)
from quote_api import ratelimit
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.deps import (
    get_auth,
    get_cache,
    get_clock_today,
    get_db,
    get_lang,
    require_customer,
)
from quote_api.documents import store as documents
from quote_api.errors import ApiError
from quote_api.services import lifecycle, line_text, submission, views

router = APIRouter(prefix="/api/v1", tags=["quotes"])
QuoteNo = Path(pattern=QUOTE_NO, description="Quote number, e.g. Q-2026-000123")
ERRORS = {
    401: {"model": ErrorResponse, "description": "No login"},
    403: {"model": ErrorResponse, "description": "Not allowed"},
    404: {"model": ErrorResponse, "description": "Not found (or not yours)"},
    409: {"model": ErrorResponse, "description": "Not possible in the quote's state"},
    422: {"model": ErrorResponse, "description": "Invalid input"},
    429: {"model": ErrorResponse, "description": "Rate limit reached (Retry-After)"},
}


@router.post(
    "/quotes",
    status_code=201,
    summary="Submit a freight request and get the priced options",
    response_model=QuoteResponse,
    responses={
        200: {
            "model": QuoteResponse,
            "description": "Replay: the same request was answered before",
        },
        **ERRORS,
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": {"$ref": "#/components/schemas/QuoteRequestBody"}}
            },
        }
    },
)
@ratelimit.account
def create_quote(
    request: Request,
    body: Any = Body(default=None, include_in_schema=False),
    auth: AuthContext = Depends(get_auth),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    cache: BuildAwareSnapshotCache = Depends(get_cache),
    lang: line_text.Language = Depends(get_lang),
) -> JSONResponse:
    if auth.kind == "CUSTOMER" and (
        not auth.customer_id or getattr(request.state, "account_status", "ACTIVE") == "PENDING"
    ):
        raise ApiError(403, "ACCOUNT_PENDING")  # logged in, but not linked to a customer yet
    answer = submission.submit(conn, body, auth, today, cache, lang)
    for option in answer.body.get("options") or []:
        if option.get("lines"):
            option["lines"] = line_text.localize_lines(conn, option["lines"], lang)
        if option.get("quote_number") and option.get("gross_eur") is not None:
            for action in ("DOWNLOAD_PDF", "DOWNLOAD_XLSX"):  # price shown: documents exist
                if action not in option.setdefault("allowed_actions", []):
                    option["allowed_actions"].append(action)
    headers = {}
    if answer.replay:
        headers["Idempotent-Replay"] = "true"
    options = answer.body.get("options") or []
    if answer.status in (200, 201) and options and options[0].get("quote_number"):
        if auth.kind == "CUSTOMER":
            headers["Location"] = f"/api/v1/quotes/{options[0]['quote_number']}"
    return JSONResponse(answer.body, status_code=answer.status, headers=headers)


@router.get("/quotes", response_model=QuoteList, responses=ERRORS, summary="My quotes")
@ratelimit.account
def list_quotes(
    request: Request,
    status: QuoteStatus | None = Query(default=None, description="Only quotes in this state"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
    auth: AuthContext = Depends(require_customer),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> QuoteList:
    lifecycle.expire_due(conn, today, customer_id=auth.customer_id)
    items, total = views.customer_quotes(conn, auth.customer_id, status, limit, offset)
    return QuoteList(items=items, total=total, limit=limit, offset=offset)


def own_quote(conn: psycopg.Connection, quote_no: str, auth: AuthContext, today) -> dict:
    lifecycle.expire_due(conn, today, quote_id=quote_no, customer_id=auth.customer_id)
    row = views.latest(conn, quote_no)
    if row is None or row["customer_id"] != auth.customer_id:
        raise ApiError(404, "NOT_FOUND")
    return row


@router.get("/quotes/{quote_no}", response_model=QuoteDetail, responses=ERRORS, summary="One quote")
@ratelimit.account
def get_quote(
    request: Request,
    quote_no: str = QuoteNo,
    auth: AuthContext = Depends(require_customer),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    lang: line_text.Language = Depends(get_lang),
) -> QuoteDetail:
    return views.detail(conn, own_quote(conn, quote_no, auth, today), today, lang)


@router.post(
    "/quotes/{quote_no}/accept",
    response_model=ActionResult,
    responses=ERRORS,
    summary="Accept an option of the request (the other options are withdrawn)",
)
@ratelimit.account
def accept_quote(
    request: Request,
    body: AcceptBody,
    quote_no: str = QuoteNo,
    auth: AuthContext = Depends(require_customer),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> ActionResult:
    row = own_quote(conn, quote_no, auth, today)
    return lifecycle.accept(conn, row, body.option, auth, today)


@router.post(
    "/quotes/{quote_no}/decline",
    response_model=ActionResult,
    responses=ERRORS,
    summary="Decline a quote with a reason",
)
@ratelimit.account
def decline_quote(
    request: Request,
    body: DeclineBody,
    quote_no: str = QuoteNo,
    auth: AuthContext = Depends(require_customer),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> ActionResult:
    row = own_quote(conn, quote_no, auth, today)
    return lifecycle.decline(conn, row, body.reason, body.text, auth, today)


@router.get(
    "/quotes/{quote_no}/request",
    # The schema of the request body itself (not an answer variant of it, see main.openapi)
    responses={
        200: {
            "description": "The stored request as a request body",
            "content": {
                "application/json": {"schema": {"$ref": "#/components/schemas/QuoteRequestBody"}}
            },
        },
        **ERRORS,
    },
    summary="The request behind a quote, to pre-fill 'change request' (new request_id needed)",
)
@ratelimit.account
def get_quote_request(
    request: Request,
    quote_no: str = QuoteNo,
    auth: AuthContext = Depends(require_customer),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> JSONResponse:
    row = own_quote(conn, quote_no, auth, today)
    body = QuoteRequestBody.model_validate(views.request_body(conn, row))
    return JSONResponse(body.model_dump(mode="json", exclude_none=True))


DOWNLOAD_RESPONSES = {
    200: {
        "description": "The document (PDF or Excel), as attachment",
        "content": {
            "application/pdf": {},
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {},
        },
    },
    **ERRORS,
}


def document_response(doc: documents.Document) -> Response:
    return Response(
        doc.content,
        media_type=doc.media_type,
        headers={"Content-Disposition": f'attachment; filename="{doc.filename}"'},
    )


@router.get(
    "/quotes/{quote_no}/{kind}",
    responses=DOWNLOAD_RESPONSES,
    response_class=Response,
    summary="The quote as PDF or Excel (once the price has been shown)",
)
@ratelimit.account
def download_quote(
    request: Request,
    kind: Literal["pdf", "xlsx"],
    quote_no: str = QuoteNo,
    lang: Literal["de", "en"] | None = Query(default=None, description="Default: Accept-Language"),
    auth: AuthContext = Depends(require_customer),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    header_lang: line_text.Language = Depends(get_lang),
) -> Response:
    row = own_quote(conn, quote_no, auth, today)
    folder = request.app.state.settings.api.documents.folder
    doc = documents.get(conn, row, kind, lang or header_lang, folder, auth.user_id, today)
    return document_response(doc)
