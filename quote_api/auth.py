"""Login with Keycloak tokens (phase 11, decision 118).

The website logs in at Keycloak and sends the access token (a JWT) as
"Authorization: Bearer <token>". The API checks it here without asking Keycloak:

  signature   RS256 with Keycloak's public key from the JWKS endpoint (cached; a new key
              id triggers one new fetch, so key rotation works)
  iss         exactly the configured issuer (https://localhost:8443/auth/realms/freight)
  aud         must contain "quote-api" (added by an audience mapper of the web client)
  exp / nbf   with a small leeway for clock differences
  roles       realm_access.roles (customer, analyst, admin)

The person behind the token is app.web_user, found by the subject (sub). At the first
login the user is created with status PENDING (or, for users created before phase 11,
linked by the verified e-mail); the customer of the e-mail domain is only suggested -
an administrator links it (routers/admin.py). Effective role = the role in app.web_user,
and the token must carry the same role (roles are granted in Keycloak AND in the API).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import jwt
import psycopg

from quote_api.errors import ApiError

ROLE_NAMES = {"CUSTOMER": "customer", "ANALYST": "analyst", "ADMIN": "admin"}


@dataclass(frozen=True)
class TokenUser:
    subject: str
    email: str | None
    email_verified: bool
    name: str | None
    roles: frozenset[str]


class TokenVerifier:
    """Checks access tokens; keys from a JWKS URL (production) or given keys (tests)."""

    def __init__(
        self,
        issuer: str,
        audience: str,
        *,
        jwks_url: str | None = None,
        keys: dict[str, Any] | None = None,
        leeway_seconds: int = 30,
        jwks_cache_seconds: int = 300,
    ):
        if not jwks_url and not keys:
            raise ValueError("TokenVerifier needs a jwks_url or keys")
        self.issuer = issuer
        self.audience = audience
        self.leeway = leeway_seconds
        self.keys = keys or {}
        self.jwks = (
            jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=jwks_cache_seconds, timeout=5)
            if jwks_url
            else None
        )

    def _key(self, token: str) -> Any:
        kid = jwt.get_unverified_header(token).get("kid")
        if kid in self.keys:
            return self.keys[kid]
        if self.jwks is None:
            raise jwt.InvalidTokenError("unknown key id")
        return self.jwks.get_signing_key(kid).key

    def verify(self, token: str) -> TokenUser:
        """TokenUser, or ApiError 401 TOKEN_INVALID / TOKEN_EXPIRED (never the reason in
        detail: the log has the request id, the client only the code)."""
        try:
            claims = jwt.decode(
                token,
                self._key(token),
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.ExpiredSignatureError:
            raise ApiError(401, "TOKEN_EXPIRED", headers=_challenge("invalid_token")) from None
        except (jwt.PyJWTError, ValueError):
            raise ApiError(401, "TOKEN_INVALID", headers=_challenge("invalid_token")) from None
        roles = (claims.get("realm_access") or {}).get("roles") or []
        return TokenUser(
            subject=str(claims["sub"]),
            email=claims.get("email"),
            email_verified=bool(claims.get("email_verified")),
            name=claims.get("name") or claims.get("preferred_username"),
            roles=frozenset(r for r in roles if isinstance(r, str)),
        )


def _challenge(error: str | None = None) -> dict[str, str]:
    value = 'Bearer realm="freight"'
    return {"WWW-Authenticate": f'{value}, error="{error}"' if error else value}


def bearer_challenge() -> dict[str, str]:
    return _challenge()


def _domain_customer(conn: psycopg.Connection, email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    row = conn.execute(
        "SELECT customer_id FROM app.customer_domain WHERE email_domain = %s "
        "AND approved_at IS NOT NULL",
        (email.rsplit("@", 1)[1].lower(),),
    ).fetchone()
    return row[0] if row else None


def account(conn: psycopg.Connection, user: TokenUser) -> tuple[str, str | None, str, str]:
    """(user_id, customer_id, role, status) of the token's person; creates or links the
    account at the first login and notes the login time."""
    row = conn.execute(
        "UPDATE app.web_user SET last_login_at = now() WHERE subject = %s "
        "RETURNING user_id, customer_id, role, status",
        (user.subject,),
    ).fetchone()
    if row is not None:
        return row
    if not user.email or "@" not in user.email:
        raise ApiError(403, "ACCOUNT_EMAIL_MISSING")
    if user.email_verified:
        # an account created before phase 11 (development users): link it once
        row = conn.execute(
            "UPDATE app.web_user SET subject = %s, last_login_at = now() "
            "WHERE email = %s AND subject IS NULL RETURNING user_id, customer_id, role, status",
            (user.subject, user.email),
        ).fetchone()
        if row is not None:
            return row
    row = conn.execute(
        "INSERT INTO app.web_user (user_id, subject, email, name, role, status, "
        "suggested_customer_id, last_login_at) "
        "VALUES (%s, %s, %s, %s, 'CUSTOMER', 'PENDING', %s, now()) "
        "ON CONFLICT DO NOTHING RETURNING user_id, customer_id, role, status",
        (user.subject, user.subject, user.email, user.name, _domain_customer(conn, user.email)),
    ).fetchone()
    if row is None:
        # a parallel first request of the same person may have linked or created the
        # account a moment ago; otherwise the e-mail belongs to someone else: no takeover
        row = conn.execute(
            "SELECT user_id, customer_id, role, status FROM app.web_user WHERE subject = %s",
            (user.subject,),
        ).fetchone()
        if row is None:
            raise ApiError(403, "ACCOUNT_EMAIL_TAKEN")
    return row
