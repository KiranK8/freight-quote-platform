"""Admin endpoints (role ADMIN): state of the API and a manual cache refresh."""

from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from common.contracts.messages import AuthContext
from quote_api import __version__
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.deps import get_cache, get_clock_today, get_db, require_admin
from quote_api.routers.quotes import ERRORS

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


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
