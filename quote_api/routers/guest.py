"""Guest endpoints: a guest reaches their request only through the private link (token).

Since contract 1.5 (decision 123) the link belongs to the REQUEST: /guest/requests/{token}
shows all options side by side; accept, decline and documents name the option by its
quote number. Older links of one option (/guest/quotes/{token}) keep working and answer
with guest_request_link, which the website follows.

The token is a 43-character random value (store.py); it is looked up by its first 8
characters and compared in full in constant time (views.by_token). A wrong token gives
404. Guests share the guest rate limit (10/hour per IP), which also slows down guessing.
"""

from __future__ import annotations

from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import Response

from common.contracts.mapping import GUEST_LINK
from common.contracts.messages import (
    AcceptBody,
    ActionResult,
    AuthContext,
    DeclineBody,
    GuestRequest,
    QuoteDetail,
)
from quote_api import ratelimit
from quote_api.deps import get_auth, get_clock_today, get_db, get_lang
from quote_api.documents import store as documents
from quote_api.errors import ApiError
from quote_api.routers.quotes import DOWNLOAD_RESPONSES, ERRORS, QuoteNo, document_response
from quote_api.services import lifecycle, views
from quote_api.services.line_text import Language

router = APIRouter(prefix="/api/v1/guest", tags=["guest"])
Token = Path(min_length=32, max_length=100, description="Private token of the guest link")


def guest_quote(conn: psycopg.Connection, token: str, today) -> dict:
    row = views.by_token(conn, token)
    if row is None:
        raise ApiError(404, "NOT_FOUND")
    if lifecycle.expire_due(conn, today, quote_id=row["quote_id"]):
        row = views.by_token(conn, token)
    return row


def request_quote(conn: psycopg.Connection, token: str, quote_no: str, today) -> dict:
    """An option of the guest's request (any other quote number: 404)."""
    found = views.request_by_token(conn, token)
    if found is None:
        raise ApiError(404, "NOT_FOUND")
    lifecycle.expire_due(conn, today, rfq_id=found["rfq_id"])
    row = views.latest(conn, quote_no)
    if row is None or row["rfq_id"] != found["rfq_id"]:
        raise ApiError(404, "NOT_FOUND")
    return row


@router.get(
    "/requests/{token}",
    response_model=GuestRequest,
    responses=ERRORS,
    summary="The guest's request with all options (the private link, 1.5)",
)
@ratelimit.account
def get_guest_request(
    request: Request,
    token: str = Token,
    auth: AuthContext = Depends(get_auth),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    lang: Language = Depends(get_lang),
) -> GuestRequest:
    found = views.request_by_token(conn, token)
    if found is None:
        raise ApiError(404, "NOT_FOUND")
    lifecycle.expire_due(conn, today, rfq_id=found["rfq_id"])
    rows = views.request_quotes(conn, found["rfq_id"])
    return GuestRequest(
        guest_link=GUEST_LINK.format(token=token),
        options=[views.detail(conn, r, today, lang) for r in rows],
    )


@router.post(
    "/requests/{token}/quotes/{quote_no}/accept",
    response_model=ActionResult,
    responses=ERRORS,
    summary="Accept an option of the guest's request",
)
@ratelimit.account
def accept_guest_request(
    request: Request,
    body: AcceptBody,
    token: str = Token,
    quote_no: str = QuoteNo,
    auth: AuthContext = Depends(get_auth),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> ActionResult:
    row = request_quote(conn, token, quote_no, today)
    return lifecycle.accept(conn, row, body.option, auth, today)


@router.post(
    "/requests/{token}/quotes/{quote_no}/decline",
    response_model=ActionResult,
    responses=ERRORS,
    summary="Decline an option of the guest's request",
)
@ratelimit.account
def decline_guest_request(
    request: Request,
    body: DeclineBody,
    token: str = Token,
    quote_no: str = QuoteNo,
    auth: AuthContext = Depends(get_auth),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> ActionResult:
    row = request_quote(conn, token, quote_no, today)
    return lifecycle.decline(conn, row, body.reason, body.text, auth, today)


@router.get(
    "/requests/{token}/quotes/{quote_no}/{kind}",
    responses=DOWNLOAD_RESPONSES,
    response_class=Response,
    summary="An option of the guest's request as PDF or Excel",
)
@ratelimit.account
def download_guest_request(
    request: Request,
    kind: Literal["pdf", "xlsx"],
    token: str = Token,
    quote_no: str = QuoteNo,
    lang: Literal["de", "en"] | None = Query(default=None, description="Default: Accept-Language"),
    auth: AuthContext = Depends(get_auth),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    header_lang: Language = Depends(get_lang),
) -> Response:
    row = request_quote(conn, token, quote_no, today)
    folder = request.app.state.settings.api.documents.folder
    return document_response(
        documents.get(conn, row, kind, lang or header_lang, folder, None, today)
    )


# --- older per-option links (before 1.5): still valid; they name the request's link ------


@router.get("/quotes/{token}", response_model=QuoteDetail, responses=ERRORS, summary="Guest quote")
@ratelimit.account
def get_guest_quote(
    request: Request,
    token: str = Token,
    auth: AuthContext = Depends(get_auth),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    lang: Language = Depends(get_lang),
) -> QuoteDetail:
    row = guest_quote(conn, token, today)
    detail = views.detail(conn, row, today, lang)
    return detail.model_copy(
        update={"guest_request_link": views.guest_request_link(conn, row["rfq_id"])}
    )


@router.post(
    "/quotes/{token}/accept", response_model=ActionResult, responses=ERRORS, summary="Accept"
)
@ratelimit.account
def accept_guest_quote(
    request: Request,
    body: AcceptBody,
    token: str = Token,
    auth: AuthContext = Depends(get_auth),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> ActionResult:
    row = guest_quote(conn, token, today)
    return lifecycle.accept(conn, row, body.option, auth, today)


@router.post(
    "/quotes/{token}/decline", response_model=ActionResult, responses=ERRORS, summary="Decline"
)
@ratelimit.account
def decline_guest_quote(
    request: Request,
    body: DeclineBody,
    token: str = Token,
    auth: AuthContext = Depends(get_auth),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> ActionResult:
    row = guest_quote(conn, token, today)
    return lifecycle.decline(conn, row, body.reason, body.text, auth, today)


@router.get(
    "/quotes/{token}/{kind}",
    responses=DOWNLOAD_RESPONSES,
    response_class=Response,
    summary="The guest's quote as PDF or Excel",
)
@ratelimit.account
def download_guest_quote(
    request: Request,
    kind: Literal["pdf", "xlsx"],
    token: str = Token,
    lang: Literal["de", "en"] | None = Query(default=None, description="Default: Accept-Language"),
    auth: AuthContext = Depends(get_auth),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    header_lang: Language = Depends(get_lang),
) -> Response:
    row = guest_quote(conn, token, today)
    folder = request.app.state.settings.api.documents.folder
    return document_response(
        documents.get(conn, row, kind, lang or header_lang, folder, None, today)
    )
