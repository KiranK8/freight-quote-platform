"""FastAPI dependencies: what an endpoint asks for in its parameters.

get_db       one database connection per request (from the pool, as api_user) inside one
             transaction: committed when the endpoint finishes or refuses with an ApiError
             (e.g. a quote marked EXPIRED before "accept" stays EXPIRED), rolled back on any
             other error. Always used as Depends(get_db, scope="function"): the commit happens
             BEFORE the answer is sent, so a client never sees a 201 for something that is
             not saved yet (FastAPI's default would commit after sending).
             Tests swap the connection source (app.state.db_source).
get_auth     who is asking -> AuthContext: "Authorization: Bearer <Keycloak token>" checked
             by auth.py (401 TOKEN_INVALID / TOKEN_EXPIRED), the account in app.web_user
             (created PENDING at the first login), the token must carry the account's
             role (403 ROLE_MISSING), BLOCKED -> 403; no header = guest (decision 118)
require_*    role checks: 401 without login, 403 with the wrong role; require_active and
             everything above it refuse PENDING accounts (403 ACCOUNT_PENDING)
get_clock / get_cache   today's date and the snapshot cache from the app state
get_lang     de or en from Accept-Language (price line texts, contract 1.3)
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import psycopg
from fastapi import Depends, Header, Request

from common.contracts.messages import AuthContext
from quote_api.auth import ROLE_NAMES, account, bearer_challenge
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.errors import ApiError
from quote_api.services import line_text
from quote_api.services.line_text import Language


def get_db(request: Request) -> Iterator[psycopg.Connection]:
    with request.app.state.db_source() as conn:
        tx = conn.transaction()
        tx.__enter__()
        try:
            yield conn
        except ApiError:
            tx.__exit__(None, None, None)  # a business refusal: keep what was done
            raise
        except BaseException as exc:
            tx.__exit__(type(exc), exc, exc.__traceback__)
            raise
        else:
            tx.__exit__(None, None, None)


def get_clock_today(request: Request) -> date:
    return request.app.state.clock.today()


def get_cache(request: Request) -> BuildAwareSnapshotCache:
    return request.app.state.cache


def get_lang(
    accept_language: str | None = Header(
        default=None, description="Language of price line texts: de (default) or en"
    ),
) -> Language:
    return line_text.language(accept_language)


def get_auth(
    request: Request,
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    authorization: str | None = Header(
        default=None, description="Bearer access token from Keycloak; none = guest"
    ),
) -> AuthContext:
    """Who asks: a Keycloak token (auth.py) or, without one, a guest (decision 119: no
    captcha; guests are limited per IP and need an e-mail)."""
    if not authorization:
        auth = AuthContext(kind="GUEST")
        request.state.role = "guest"
        request.state.auth = auth
        return auth
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise ApiError(401, "TOKEN_INVALID", headers=bearer_challenge())
    user = request.app.state.tokens.verify(token.strip())
    user_id, customer_id, role, status = account(conn, user)
    request.state.role = role.lower()
    if ROLE_NAMES[role] not in user.roles:
        raise ApiError(403, "ROLE_MISSING", detail=ROLE_NAMES[role])
    if status == "BLOCKED":
        raise ApiError(403, "ACCOUNT_BLOCKED")
    auth = AuthContext(
        kind="CUSTOMER" if role == "CUSTOMER" else "ANALYST",
        role=role,
        user_id=user_id,
        customer_id=customer_id if role == "CUSTOMER" else None,
    )
    request.state.auth = auth
    request.state.account_status = status
    return auth


def require_user(auth: AuthContext = Depends(get_auth)) -> AuthContext:
    """Any logged-in user, also one whose account is still PENDING (e.g. GET /me)."""
    if auth.kind == "GUEST":
        raise ApiError(401, "LOGIN_REQUIRED", headers=bearer_challenge())
    return auth


def require_active(request: Request, auth: AuthContext = Depends(require_user)) -> AuthContext:
    if getattr(request.state, "account_status", "ACTIVE") == "PENDING":
        raise ApiError(403, "ACCOUNT_PENDING")
    return auth


def require_customer(auth: AuthContext = Depends(require_active)) -> AuthContext:
    if auth.role != "CUSTOMER":
        raise ApiError(403, "FORBIDDEN")
    if not auth.customer_id:
        raise ApiError(403, "ACCOUNT_PENDING")
    return auth


def require_analyst(auth: AuthContext = Depends(require_active)) -> AuthContext:
    if auth.role not in ("ANALYST", "ADMIN"):
        raise ApiError(403, "FORBIDDEN")
    return auth


def require_admin(auth: AuthContext = Depends(require_active)) -> AuthContext:
    if auth.role != "ADMIN":
        raise ApiError(403, "FORBIDDEN")
    return auth
