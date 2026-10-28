"""Middleware: code that runs around every request, before and after the endpoint.

Order (outermost first, set in main.create_app):
  RequestContext   request id (X-Request-ID in and out), timing, one JSON access log line,
                   and a last safety net: an unexpected error becomes a 500 ErrorResponse
                   with an error_id (no stack trace to the client)
  SecurityHeaders  nosniff, frame DENY, no referrer, strict Content-Security-Policy,
                   no caching of API answers
  CORS             (Starlette's CORSMiddleware) only the configured origins
  BodySizeLimit    bodies over max_body_bytes -> 413 before the app reads them
Pure ASGI classes (no BaseHTTPMiddleware): they do not buffer answers and keep the
request's context variables.
"""

from __future__ import annotations

import logging
import re
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from common.contracts.messages import ErrorResponse
from common.contracts.validation import error
from quote_api.logs import client_hash, request_id_var

access_log = logging.getLogger("quote_api.access")
log = logging.getLogger("quote_api")
REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,64}\Z")


def _error(scope: Scope, status: int, code: str, detail=None, error_id=None) -> JSONResponse:
    body = ErrorResponse(errors=[error(code, None, detail)], error_id=error_id)
    return JSONResponse(body.model_dump(mode="json"), status_code=status)


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp, salt: str):
        self.app = app
        self.salt = salt

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        given = dict(scope.get("headers", [])).get(b"x-request-id", b"").decode("latin-1")
        request_id = given if REQUEST_ID_RE.match(given) else uuid.uuid4().hex
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status = {"code": 500, "sent": False}

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"], status["sent"] = message["status"], True
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception as exc:  # noqa: BLE001 - last safety net, logged with an id
            error_id = uuid.uuid4().hex[:12]
            log.error("unexpected error %s", error_id, exc_info=exc)
            if not status["sent"]:
                response = _error(scope, 500, "INTERNAL_ERROR", error_id, error_id)
                await response(scope, receive, send_with_id)
        finally:
            route = scope.get("route")
            client = scope.get("client")
            access_log.info(
                "request",
                extra={
                    "role": state.get("role", "anonymous"),
                    "method": scope.get("method"),
                    "endpoint": getattr(route, "path", None) or "<no route>",
                    "status": status["code"],
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                    "client": client_hash(client[0] if client else None, self.salt),
                },
            )
            request_id_var.reset(token)


DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# Swagger UI / ReDoc (dev only) load their scripts and styles from a CDN.
DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; img-src 'self' data: https://fastapi.tiangolo.com; "
    "worker-src blob:; frame-ancestors 'none'"
)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        docs = scope["path"].startswith(DOCS_PATHS)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "no-referrer")
                headers.setdefault("Content-Security-Policy", DOCS_CSP if docs else API_CSP)
                if not docs:
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodySizeLimitMiddleware:
    """Reads the body first (at most max_bytes) and hands it on; more -> 413."""

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH"):
            await self.app(scope, receive, send)
            return
        limit_text = f"{self.max_bytes // 1024} KB"
        length = dict(scope.get("headers", [])).get(b"content-length")
        if length is not None and length.isdigit() and int(length) > self.max_bytes:
            await _error(scope, 413, "BODY_TOO_LARGE", limit_text)(scope, receive, send)
            return
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_bytes:
                await _error(scope, 413, "BODY_TOO_LARGE", limit_text)(scope, receive, send)
                return
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        body = b"".join(chunks)
        delivered = False

        async def replay() -> Message:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
