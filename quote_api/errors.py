"""Every error leaves the API in the ErrorResponse format of the contract (decision 100).

ApiError            a business refusal raised by services and dependencies (401, 403, 404,
                    409, 422, 429, 503); the request's transaction is still committed, so a
                    quote marked EXPIRED on the way stays EXPIRED
handlers            FastAPI validation errors (bad body, malformed JSON, wrong query
                    values) -> 422 with field and code; unknown path -> 404; wrong method
                    -> 405; rate limit -> 429 with Retry-After; database unreachable -> 503;
                    anything else -> 500 with an error_id only (details only in the log)
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from common.contracts.messages import ErrorItem, ErrorResponse
from common.contracts.validation import error, json_path

log = logging.getLogger("quote_api")


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        field: str | None = None,
        detail: Any = None,
        headers: dict[str, str] | None = None,
        errors: list[ErrorItem] | None = None,
        request_id: str | None = None,
    ):
        self.request_id = request_id  # the body's request_id, if the error is about one
        self.status = status
        self.code = code
        self.headers = headers or {}
        self.errors = errors or [error(code, field, detail)]
        super().__init__(f"{status} {code}")


def error_json(
    status: int,
    errors: list[ErrorItem],
    request: Request | None = None,
    headers: dict[str, str] | None = None,
    error_id: str | None = None,
    request_id: str | None = None,
) -> JSONResponse:
    """request_id is the request_id of a submitted body (contract); the id of the HTTP
    call is in the X-Request-ID header."""
    body = ErrorResponse(request_id=request_id, errors=errors, error_id=error_id)
    return JSONResponse(body.model_dump(mode="json"), status_code=status, headers=headers)


def validation_items(errors: list[dict]) -> list[ErrorItem]:
    """FastAPI/Pydantic errors -> contract errors (same codes as the phase 8 body check)."""
    items = []
    for e in errors:
        loc = tuple(e.get("loc", ()))
        where = loc[0] if loc else None
        path = json_path(loc[1:]) if where == "body" else None
        if where in ("query", "path", "header"):
            path = f"{where}.{json_path(loc[1:])}"
        kind = e.get("type", "")
        if kind == "json_invalid":
            ctx = e.get("ctx") or {}
            items.append(error("BODY_INVALID_JSON", None, ctx.get("error", "syntax error")))
        elif kind == "missing":
            items.append(error("FIELD_REQUIRED", path))
        elif kind == "extra_forbidden":
            items.append(error("FIELD_NOT_ALLOWED", path))
        else:
            items.append(error("FIELD_INVALID", path, e.get("msg", "")))
    return items


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return error_json(exc.status, exc.errors, request, exc.headers, request_id=exc.request_id)

    @app.exception_handler(RequestValidationError)
    def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_json(422, validation_items(list(exc.errors())), request)

    @app.exception_handler(StarletteHTTPException)
    def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 405:
            return error_json(405, [error("METHOD_NOT_ALLOWED", None)], request)
        if exc.status_code == 404:
            return error_json(404, [error("NOT_FOUND", None)], request)
        if exc.status_code == 400:  # body not decodable (e.g. not UTF-8): a body error
            return error_json(422, [error("BODY_INVALID_JSON", None, "not UTF-8 JSON")], request)
        return error_json(exc.status_code, [error("REQUEST_INVALID", None)], request)

    @app.exception_handler(RateLimitExceeded)
    def _rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        retry = retry_after(request)
        return error_json(
            429, [error("RATE_LIMITED", None, retry)], request, {"Retry-After": str(retry)}
        )

    @app.exception_handler(PoolTimeout)
    @app.exception_handler(psycopg.OperationalError)
    def _database_down(request: Request, exc: Exception) -> JSONResponse:
        log.error("database unavailable: %s", type(exc).__name__)
        return error_json(503, [error("SERVICE_UNAVAILABLE", None)], request, {"Retry-After": "30"})

    @app.exception_handler(Exception)
    def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        error_id = uuid.uuid4().hex[:12]
        log.error("unexpected error %s", error_id, exc_info=exc)
        return error_json(
            500, [error("INTERNAL_ERROR", None, error_id)], request, error_id=error_id
        )


def retry_after(request: Request) -> int:
    """Seconds until the exceeded window resets (slowapi keeps the limit on request.state)."""
    view = getattr(request.state, "view_rate_limit", None)
    limiter = getattr(request.app.state, "limiter", None)
    if view is None or limiter is None:
        return 60
    try:
        reset, _remaining = limiter.limiter.get_window_stats(view[0], *view[1])
        return max(1, int(reset - time.time()) + 1)
    except Exception:  # noqa: BLE001 - a missing value must not turn the 429 into a 500
        return 60
