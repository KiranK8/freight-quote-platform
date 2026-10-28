"""Login with tokens, accounts and the trusted proxy (phase 11, decisions 118 and 121)."""

from __future__ import annotations

import base64
import json

import pytest

from quote_api.proxy import TrustedProxies
from tests.api.conftest import ADMIN, ANALYST, CUSTOMER_4711, body, submit
from tests.api.tokens import AUDIENCE, ISSUER, bearer, other_key, pending_bearer, token

pytestmark = pytest.mark.api


def code(r) -> str:
    return r.json()["errors"][0]["code"]


@pytest.mark.db
def test_valid_token_links_the_development_account(client):
    me = client.get("/api/v1/me", headers=CUSTOMER_4711)
    assert me.status_code == 200
    assert (me.json()["user_id"], me.json()["status"]) == ("dev-customer-4711", "ACTIVE")


@pytest.mark.db
@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        (bearer("dev-customer-4711", lifetime=-120), "TOKEN_EXPIRED"),
        (bearer("dev-customer-4711", aud="another-api"), "TOKEN_INVALID"),
        (bearer("dev-customer-4711", iss="https://elsewhere.example/realms/x"), "TOKEN_INVALID"),
        (bearer("dev-customer-4711", key=other_key()), "TOKEN_INVALID"),
        ({"Authorization": "Bearer not-a-token"}, "TOKEN_INVALID"),
        ({"Authorization": "Basic a2V5OnZhbHVl"}, "TOKEN_INVALID"),
    ],
    ids=["expired", "wrong-aud", "wrong-iss", "other-key", "garbage", "basic"],
)
def test_bad_tokens_are_401(client, headers, expected):
    r = client.get("/api/v1/quotes", headers=headers)
    assert r.status_code == 401 and code(r) == expected
    assert r.headers["WWW-Authenticate"].startswith("Bearer")


@pytest.mark.db
def test_tampered_payload_is_401(client):
    head, payload, signature = bearer("dev-customer-2250")["Authorization"][7:].split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["sub"] = "sub-dev-customer-4711"  # pretend to be someone else
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    r = client.get(
        "/api/v1/quotes", headers={"Authorization": f"Bearer {head}.{forged}.{signature}"}
    )
    assert r.status_code == 401 and code(r) == "TOKEN_INVALID"


@pytest.mark.db
def test_token_without_the_accounts_role_is_403(client):
    r = client.get("/api/v1/analyst/queue", headers=bearer("dev-analyst", roles=["customer"]))
    assert r.status_code == 403 and code(r) == "ROLE_MISSING"


@pytest.mark.db
def test_blocked_account_is_403(client):
    r = client.get("/api/v1/me", headers=bearer("dev-customer-blocked"))
    assert r.status_code == 403 and code(r) == "ACCOUNT_BLOCKED"


@pytest.mark.db
def test_first_login_is_pending_until_an_admin_links_the_customer(client):
    newcomer = pending_bearer()
    me = client.get("/api/v1/me", headers=newcomer).json()
    assert (me["status"], me["customer_id"], me["role"]) == ("PENDING", None, "CUSTOMER")
    for r in (
        client.get("/api/v1/quotes", headers=newcomer),
        client.post("/api/v1/quotes", json=body(), headers=newcomer),
    ):
        assert r.status_code == 403 and code(r) == "ACCOUNT_PENDING"

    pending = client.get("/api/v1/admin/users?status=PENDING", headers=ADMIN).json()["items"]
    row = next(u for u in pending if u["user_id"] == me["user_id"])
    assert row["suggested_customer_id"] == "4711"  # from the e-mail domain

    # only an administrator may link
    link = f"/api/v1/admin/users/{me['user_id']}/link"
    assert client.post(link, json={"customer_id": "4711"}, headers=ANALYST).status_code == 403
    unknown = client.post(link, json={"customer_id": "999999"}, headers=ADMIN)
    assert unknown.status_code == 422 and code(unknown) == "CUSTOMER_UNKNOWN_FOR_LINK"
    linked = client.post(link, json={"customer_id": "4711"}, headers=ADMIN).json()
    assert (linked["status"], linked["customer_id"]) == ("ACTIVE", "4711")

    # now the contract prices of 4711 (worked example 592.76)
    quote = submit(client, body(), newcomer)["options"][0]
    assert quote["gross_eur"] == "592.76"

    blocked = client.post(f"/api/v1/admin/users/{me['user_id']}/block", headers=ADMIN).json()
    assert blocked["status"] == "BLOCKED"
    assert code(client.get("/api/v1/me", headers=newcomer)) == "ACCOUNT_BLOCKED"


@pytest.mark.db
def test_admin_sets_a_role_but_the_token_must_carry_it_too(client):
    newcomer = pending_bearer()
    user_id = client.get("/api/v1/me", headers=newcomer).json()["user_id"]
    client.post(f"/api/v1/admin/users/{user_id}/link", json={"customer_id": "4711"}, headers=ADMIN)
    role = client.post(
        f"/api/v1/admin/users/{user_id}/role", json={"role": "ANALYST"}, headers=ADMIN
    )
    assert role.json()["role"] == "ANALYST"
    # the same token (realm role "customer" only) is no longer enough
    r = client.get("/api/v1/me", headers=newcomer)
    assert r.status_code == 403 and code(r) == "ROLE_MISSING"
    admin_id = client.get("/api/v1/me", headers=ADMIN).json()["user_id"]
    own = client.post(f"/api/v1/admin/users/{admin_id}/block", headers=ADMIN)
    assert own.status_code == 403  # nobody blocks themselves


@pytest.mark.db
def test_unverified_email_of_an_existing_account_is_not_taken_over(client):
    intruder = token(
        "sub-intruder",
        email="einkauf.4711@kunde.example",
        email_verified=False,
        roles=["customer"],
    )
    r = client.get("/api/v1/me", headers={"Authorization": f"Bearer {intruder}"})
    assert r.status_code == 403 and code(r) == "ACCOUNT_EMAIL_TAKEN"


def test_test_tokens_use_the_configured_issuer_and_audience():
    assert ISSUER.endswith("/auth/realms/freight") and AUDIENCE == "quote-api"


def test_forwarded_for_only_from_trusted_proxies():
    proxies = TrustedProxies(["10.0.0.0/8", "localhost-does-not-resolve.invalid"])
    assert proxies.client_ip("10.1.2.3", "198.51.100.7") == "198.51.100.7"
    assert proxies.client_ip("10.1.2.3", "1.1.1.1, 198.51.100.7") == "198.51.100.7"
    assert proxies.client_ip("203.0.113.5", "198.51.100.7") == "203.0.113.5"  # not trusted
    assert proxies.client_ip("10.1.2.3", "nonsense") == "10.1.2.3"
    assert proxies.client_ip("10.1.2.3", None) == "10.1.2.3"
