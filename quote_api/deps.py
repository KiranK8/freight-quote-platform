"""FastAPI dependencies: what an endpoint asks for in its parameters.

get_db       one database connection per request (from the pool, as api_user) inside one
             transaction: committed when the endpoint finishes or refuses with an ApiError
             (e.g. a quote marked EXPIRED before "accept" stays EXPIRED), rolled back on any
             other error. Always used as Depends(get_db, scope="function"): the commit happens
             BEFORE the answer is sent, so a client never sees a 201 for something that is
             not saved yet (FastAPI's default would commit after sending).
             Tests swap the connection source (app.state.db_source).
get_auth     who is asking -> AuthContext. Phase 9: development login, only in APP_ENV=dev
             (decision 94): header X-Dev-User = user id in app.web_user; without it the
             caller is a guest, X-Dev-Captcha: passed marks a solved captcha. Phase 11
             replaces only this function (Keycloak token).
require_*    role checks: 401 without login, 403 with the wrong role
get_clock / get_cache   today's date and the snapshot cache from the app state
get_lang     de or en from Accept-Language (price line texts, contract 1.3)
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import psycopg
from fastapi import Depends, Header, Request

from common.contracts.messages import AuthContext
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.errors import ApiError
from quote_api.services import line_text
from quote_api.services.line_text import Language

CAPTCHA_PASSED = "passed"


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
    x_dev_user: str | None = Header(
        default=None, description="Development login (APP_ENV=dev only): user id in app.web_user"
    ),
    x_dev_captcha: str | None = Header(
        default=None, description="Development captcha for guests: 'passed'"
    ),
) -> AuthContext:
    settings = request.app.state.settings
    if settings.api.auth_mode != "dev":  # phase 11: Keycloak token check goes here
        x_dev_user = None
    if not x_dev_user:
        auth = AuthContext(kind="GUEST", captcha_verified=x_dev_captcha == CAPTCHA_PASSED)
        request.state.role = "guest"
        request.state.auth = auth
        return auth
    row = conn.execute(
        "SELECT user_id, customer_id, role, status FROM app.web_user WHERE user_id = %s",
        (x_dev_user[:100],),
    ).fetchone()
    if row is None:
        raise ApiError(401, "LOGIN_REQUIRED", headers={"WWW-Authenticate": "X-Dev-User"})
    user_id, customer_id, role, status = row
    if status != "ACTIVE":
        raise ApiError(403, "ACCOUNT_BLOCKED")
    auth = AuthContext(
        kind="CUSTOMER" if role == "CUSTOMER" else "ANALYST",
        role=role,
        user_id=user_id,
        customer_id=customer_id if role == "CUSTOMER" else None,
    )
    request.state.role = role.lower()
    request.state.auth = auth
    return auth


def require_user(auth: AuthContext = Depends(get_auth)) -> AuthContext:
    if auth.kind == "GUEST":
        raise ApiError(401, "LOGIN_REQUIRED", headers={"WWW-Authenticate": "X-Dev-User"})
    return auth


def require_customer(auth: AuthContext = Depends(require_user)) -> AuthContext:
    if auth.role != "CUSTOMER" or not auth.customer_id:
        raise ApiError(403, "FORBIDDEN")
    return auth


def require_analyst(auth: AuthContext = Depends(require_user)) -> AuthContext:
    if auth.role not in ("ANALYST", "ADMIN"):
        raise ApiError(403, "FORBIDDEN")
    return auth


def require_admin(auth: AuthContext = Depends(require_user)) -> AuthContext:
    if auth.role != "ADMIN":
        raise ApiError(403, "FORBIDDEN")
    return auth
