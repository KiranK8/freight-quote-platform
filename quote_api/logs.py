"""JSON log lines (decision 100): one object per line, easy to search and to load.

Every line: ts, level, logger, msg, request_id (if inside a request). Access lines add
role, method, endpoint (the route template, e.g. /api/v1/guest/quotes/{token} - never the
real path, which may contain a guest token), status, duration_ms and client (a salted hash
of the IP address). Never logged: names, e-mail addresses, street addresses, tokens,
request bodies.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import sys
from datetime import UTC, datetime

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)

ACCESS_FIELDS = ("role", "method", "endpoint", "status", "duration_ms", "client")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        request_id = getattr(record, "request_id", None) or request_id_var.get()
        if request_id:
            line["request_id"] = request_id
        for key in ACCESS_FIELDS:
            if hasattr(record, key):
                line[key] = getattr(record, key)
        if record.exc_info:
            line["error"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False)


def setup(level: str = "INFO") -> None:
    """JSON lines on stdout for the API loggers; uvicorn's own access log is switched off."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    for name in ("quote_api", "quote_api.access"):
        logger = logging.getLogger(name)
        logger.handlers[:] = [handler]
        logger.setLevel(level)
        logger.propagate = False
    logging.getLogger("uvicorn.access").disabled = True


def client_hash(ip: str | None, salt: str) -> str | None:
    """Salted hash of the client IP: the same client is recognisable, the address is not."""
    if not ip:
        return None
    return hashlib.sha256(f"{salt}|{ip}".encode()).hexdigest()[:16]
