"""Rate limits with slowapi (decision 98), values from config/api.yaml.

account   guests 10/hour per client IP, logged-in users 120/hour per user; one counter
          shared by all quote and guest endpoints (scope "account")
postcode  60/minute per client IP for the postcode lookup
Above the limit: 429 RATE_LIMITED with Retry-After (seconds), see errors.py.
The client IP is taken from Caddy's X-Forwarded-For when the connection comes from a
trusted proxy (proxy.py, decision 121), else the direct connection.
Counters live in memory: one API process (one Uvicorn worker) per container.
"""

from __future__ import annotations

from fastapi import Request
from slowapi import Limiter

from quote_api.config import Settings
from quote_api.proxy import client_ip

LIMITS = {"guest": "10/hour", "customer": "120/hour", "postcode": "60/minute"}


def ip_key(request: Request) -> str:
    return f"ip:{client_ip(request.scope) or 'unknown'}"


def account_key(request: Request) -> str:
    auth = getattr(request.state, "auth", None)
    if auth is not None and auth.user_id:
        return f"user:{auth.user_id}"
    return ip_key(request)


def account_limit(key: str) -> str:
    return LIMITS["customer"] if key.startswith("user:") else LIMITS["guest"]


def postcode_limit() -> str:
    return LIMITS["postcode"]


limiter = Limiter(key_func=ip_key, storage_uri="memory://", headers_enabled=False)
account = limiter.shared_limit(account_limit, scope="account", key_func=account_key)
postcode = limiter.limit(postcode_limit, key_func=ip_key)


def configure(settings: Settings) -> Limiter:
    limits = settings.api.rate_limits
    LIMITS.update(
        guest=limits.guest,
        customer=limits.customer,
        postcode=limits.postcode,
    )
    limiter.enabled = limits.enabled
    limiter.reset()
    return limiter
