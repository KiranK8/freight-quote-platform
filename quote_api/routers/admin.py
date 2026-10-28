"""Admin endpoints (role ADMIN): state of the API, a manual cache refresh and the login
accounts (link a customer, set the role, block)."""

from __future__ import annotations

import logging
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, Path, Query, Request
from psycopg.rows import dict_row
from pydantic import BaseModel

from common.contracts.messages import (
    AdminUser,
    AdminUserList,
    AuthContext,
    LinkCustomerBody,
    SetRoleBody,
)
from quote_api import __version__
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.deps import get_cache, get_clock_today, get_db, require_admin
from quote_api.errors import ApiError
from quote_api.routers.quotes import ERRORS

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])
log = logging.getLogger("quote_api.admin")


class AdminStatus(BaseModel):
    version: str
    app_env: str
    today: str
    reference_build_db: str | None
    cache: dict
    pool: dict
    quotes_by_status: dict[str, int]
    outbox_by_status: dict[str, int]
    rate_limits: dict


class CacheRefresh(BaseModel):
    cleared_entries: int
    reference_build: str | None


@router.get("/status", response_model=AdminStatus, responses=ERRORS, summary="State of the API")
def status(
    request: Request,
    auth: AuthContext = Depends(require_admin),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    cache: BuildAwareSnapshotCache = Depends(get_cache),
) -> AdminStatus:
    settings = request.app.state.settings
    build = conn.execute("SELECT build_id FROM ref.build_info").fetchone()
    quotes = dict(conn.execute("SELECT status, count(*) FROM quote.quote GROUP BY 1").fetchall())
    mails = dict(
        conn.execute("SELECT status, count(*) FROM ops.email_outbox GROUP BY 1").fetchall()
    )
    pool = request.app.state.pool
    return AdminStatus(
        version=__version__,
        app_env=settings.app_env,
        today=today.isoformat(),
        reference_build_db=build[0] if build else None,
        cache=cache.stats(),
        pool=pool.get_stats() if pool is not None else {},
        quotes_by_status=quotes,
        outbox_by_status=mails,
        rate_limits=settings.api.rate_limits.model_dump(),
    )


@router.post(
    "/cache/refresh", response_model=CacheRefresh, responses=ERRORS, summary="Reload reference data"
)
def refresh_cache(
    request: Request,
    auth: AuthContext = Depends(require_admin),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    cache: BuildAwareSnapshotCache = Depends(get_cache),
) -> CacheRefresh:
    entries = cache.stats()["entries"]
    cache.clear()
    build = cache.current_build(conn, force=True)
    return CacheRefresh(cleared_entries=entries, reference_build=build)


# --- user administration (phase 11, decision 118) -----------------------------------------
# New logins start as PENDING; only an administrator links a customer (status ACTIVE),
# changes the role or blocks an account. Each change is logged with both user ids.

USER_SQL = """
    SELECT u.user_id, u.email::text AS email, u.name, u.role, u.status, u.customer_id,
           c.name AS customer_name, u.suggested_customer_id, s.name AS suggested_customer_name,
           u.created_at, u.last_login_at
    FROM app.web_user AS u
    LEFT JOIN ref.customer AS c ON c.customer_no = u.customer_id AND c.is_current
    LEFT JOIN ref.customer AS s ON s.customer_no = u.suggested_customer_id AND s.is_current
"""


def _user(conn: psycopg.Connection, user_id: str) -> AdminUser:
    with conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute(f"{USER_SQL} WHERE u.user_id = %s", (user_id,)).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND")
    return AdminUser(**row)


@router.get("/users", response_model=AdminUserList, responses=ERRORS, summary="Login accounts")
def list_users(
    request: Request,
    status: Literal["ACTIVE", "PENDING", "BLOCKED"] | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100_000),
    auth: AuthContext = Depends(require_admin),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
) -> AdminUserList:
    where = "WHERE (%(s)s::text IS NULL OR u.status = %(s)s)"
    params = {"s": status, "l": limit, "o": offset}
    total = conn.execute(f"SELECT count(*) FROM app.web_user AS u {where}", params).fetchone()[0]
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            f"{USER_SQL} {where} ORDER BY u.created_at, u.user_id LIMIT %(l)s OFFSET %(o)s",
            params,
        ).fetchall()
    return AdminUserList(items=[AdminUser(**r) for r in rows], total=total)


def _change(conn: psycopg.Connection, auth: AuthContext, user_id: str, sql: str, *args) -> None:
    if user_id == auth.user_id:
        raise ApiError(403, "FORBIDDEN")  # no administrator changes their own account
    if conn.execute(sql, (*args, user_id)).rowcount != 1:
        raise ApiError(404, "NOT_FOUND")
    log.info("account changed", extra={"admin": auth.user_id, "user": user_id, "change": sql[:40]})


@router.post(
    "/users/{user_id}/link",
    response_model=AdminUser,
    responses=ERRORS,
    summary="Link the account to a customer and activate it",
)
def link_user(
    request: Request,
    body: LinkCustomerBody,
    user_id: str = Path(max_length=100),
    auth: AuthContext = Depends(require_admin),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
) -> AdminUser:
    known = conn.execute(
        "SELECT 1 FROM ref.customer WHERE customer_no = %s AND is_current", (body.customer_id,)
    ).fetchone()
    if known is None:
        raise ApiError(422, "CUSTOMER_UNKNOWN_FOR_LINK", "customer_id", detail=body.customer_id)
    _change(
        conn,
        auth,
        user_id,
        "UPDATE app.web_user SET customer_id = %s, status = 'ACTIVE' WHERE user_id = %s",
        body.customer_id,
    )
    return _user(conn, user_id)


@router.post(
    "/users/{user_id}/role",
    response_model=AdminUser,
    responses=ERRORS,
    summary="Set the role (the same realm role must be granted in Keycloak)",
)
def set_role(
    request: Request,
    body: SetRoleBody,
    user_id: str = Path(max_length=100),
    auth: AuthContext = Depends(require_admin),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
) -> AdminUser:
    _change(conn, auth, user_id, "UPDATE app.web_user SET role = %s WHERE user_id = %s", body.role)
    return _user(conn, user_id)


@router.post("/users/{user_id}/block", response_model=AdminUser, responses=ERRORS, summary="Block")
def block_user(
    request: Request,
    user_id: str = Path(max_length=100),
    auth: AuthContext = Depends(require_admin),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
) -> AdminUser:
    _change(conn, auth, user_id, "UPDATE app.web_user SET status = 'BLOCKED' WHERE user_id = %s")
    return _user(conn, user_id)
