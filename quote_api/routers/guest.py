"""Guest endpoints: a guest reaches their quote only through the private link (token).

The token is a 43-character random value (store.py); it is looked up by its first 8
characters and compared in full in constant time (views.by_token). A wrong token gives
404. Guests share the guest rate limit (10/hour per IP), which also slows down guessing.
"""

from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends, Path, Request

from common.contracts.messages import (
    AcceptBody,
    ActionResult,
    AuthContext,
    DeclineBody,
    QuoteDetail,
)
from quote_api import ratelimit
from quote_api.deps import get_auth, get_clock_today, get_db, get_lang
from quote_api.errors import ApiError
from quote_api.routers.quotes import ERRORS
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
    return views.detail(conn, guest_quote(conn, token, today), today, lang)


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
