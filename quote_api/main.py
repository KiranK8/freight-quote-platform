"""The quote API application (app factory).

Start locally (venv active, from the project root):
    uvicorn quote_api.main:create_app --factory --reload --port 8000
In Docker: see Dockerfile (same command without --reload).

create_app() reads and checks the settings (stops with a clear message if they are wrong),
creates the connection pool (opened in the background: the API starts even when the
database is down; /ready then says 503), the snapshot cache, the clock, the rate limiter,
the middleware, the error handlers and the routers. Tests call create_app() with their
own settings, clock or connection source.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from psycopg_pool import ConnectionPool

from common.contracts.messages import QuoteRequestBody
from quote_api import __version__, errors, logs, ratelimit
from quote_api.auth import TokenVerifier
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.clock import Clock
from quote_api.config import Settings, get_settings
from quote_api.middleware import (
    BodySizeLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from quote_api.proxy import TrustedProxies
from quote_api.routers import (
    account,
    admin,
    analyst,
    guest,
    health,
    quotes,
    reference,
)

DbSource = Callable[[], contextlib.AbstractContextManager[psycopg.Connection]]


def create_app(
    settings: Settings | None = None,
    *,
    clock: Clock | None = None,
    db_source: DbSource | None = None,
    tokens: TokenVerifier | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    logs.setup()
    pool: ConnectionPool | None = None
    if db_source is None:
        pool = ConnectionPool(
            settings.conninfo,
            min_size=settings.api.pool_min_size,
            max_size=settings.api.pool_max_size,
            timeout=settings.api.pool_timeout_seconds,
            kwargs={"autocommit": True},
            open=False,
            name="quote_api",
        )

        @contextlib.contextmanager
        def pooled() -> Iterator[psycopg.Connection]:
            with pool.connection() as conn:
                yield conn

        db_source = pooled

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if pool is not None:
            pool.open(wait=False)  # do not block the start when the database is down
        yield
        if pool is not None:
            pool.close()

    docs = settings.docs_enabled
    app = FastAPI(
        title="Quote API",
        version=__version__,
        description="Freight quotes for German domestic road freight.",
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.pool = pool
    app.state.db_source = db_source
    app.state.clock = clock or Clock(settings.api.time_zone, settings.api.fixed_today)
    app.state.cache = BuildAwareSnapshotCache(
        settings.api.cache_max_entries, settings.api.build_check_seconds
    )
    app.state.limiter = ratelimit.configure(settings)
    auth = settings.api.auth
    app.state.tokens = tokens or TokenVerifier(
        auth.issuer,
        auth.audience,
        jwks_url=auth.jwks_url,
        leeway_seconds=auth.leeway_seconds,
        jwks_cache_seconds=auth.jwks_cache_seconds,
    )
    app.state.proxies = TrustedProxies(settings.api.trusted_proxies)

    errors.install(app)
    # Added inner first: the last one added is the outermost.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.api.max_body_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept-Language",
            "X-Request-ID",
        ],
        expose_headers=[
            "X-Request-ID",
            "Idempotent-Replay",
            "Retry-After",
            "Location",
            "Content-Disposition",
        ],
        allow_credentials=False,
        max_age=600,
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware, salt=settings.api_log_salt.get_secret_value())

    for router in (health, reference, account, quotes, guest, analyst, admin):
        app.include_router(router.router)

    def openapi() -> dict:
        """OpenAPI with the request body of POST /api/v1/quotes from the contract (the
        endpoint reads raw JSON so that even unreadable requests are stored, phase 8)."""
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title, version=app.version, description=app.description, routes=app.routes
        )
        body = QuoteRequestBody.model_json_schema(ref_template="#/components/schemas/{model}")
        components = schema.setdefault("components", {}).setdefault("schemas", {})
        for name, part in body.pop("$defs", {}).items():
            components.setdefault(name, part)
        components["QuoteRequestBody"] = body
        app.openapi_schema = schema
        return schema

    app.openapi = openapi
    return app
