"""Access tokens for the in-process API tests, signed with a test key (phase 11).

The API checks tokens with Keycloak's public key. In-process tests give the app a
TokenVerifier that knows this test key instead (create_app(tokens=...)), so they need no
running Keycloak. The key pair is made fresh for every test run and never written to disk.
The claims look like Keycloak's: iss, aud, sub, email, email_verified, realm_access.roles.
"""

from __future__ import annotations

import time
import uuid

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from common.dev_users import PENDING, by_id
from quote_api.auth import TokenVerifier
from quote_api.config import AuthOptions

KID = "test-key"
_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OPTIONS = AuthOptions()
ISSUER, AUDIENCE = _OPTIONS.issuer, _OPTIONS.audience


def verifier() -> TokenVerifier:
    return TokenVerifier(ISSUER, AUDIENCE, keys={KID: _KEY.public_key()})


def token(
    subject: str,
    *,
    email: str | None,
    roles: list[str],
    name: str | None = None,
    email_verified: bool = True,
    lifetime: int = 3600,
    key=None,
    **claims,
) -> str:
    now = int(time.time())
    payload = {
        "iss": ISSUER,
        "aud": [AUDIENCE, "account"],
        "sub": subject,
        "iat": now,
        "nbf": now,
        "exp": now + lifetime,
        "email": email,
        "email_verified": email_verified,
        "name": name,
        "realm_access": {"roles": roles},
        **claims,
    }
    return jwt.encode(payload, key or _KEY, algorithm="RS256", headers={"kid": KID})


def bearer(user_id: str, **changes) -> dict[str, str]:
    """Authorization header for a development account (common/dev_users.py)."""
    user = by_id(user_id)
    args = {"email": user.email, "roles": user.realm_roles, "name": user.name, **changes}
    return {"Authorization": f"Bearer {token(f'sub-{user_id}', **args)}"}


def pending_bearer(**changes) -> dict[str, str]:
    """A person logging in for the first time (no account yet), with a fresh e-mail of the
    domain that suggests customer 4711."""
    unique = uuid.uuid4().hex[:8]
    domain = PENDING.email.rsplit("@", 1)[1]
    args = {"email": f"neu.{unique}@{domain}", "roles": ["customer"], "name": PENDING.name}
    return {"Authorization": f"Bearer {token('sub-pending-' + unique, **{**args, **changes})}"}


def other_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)
