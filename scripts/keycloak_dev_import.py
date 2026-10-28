"""Add the development and test accounts to Keycloak's realm "freight" (idempotent).

The realm itself (roles, the website client, token lifetimes, password policy) is
imported by Keycloak at its start from infra/keycloak/realm-freight.json. Test accounts
must never be part of that file. This script adds them through Keycloak's admin API
("partial import"), only on development computers:

  - the client "test-runner" from infra/keycloak/dev/freight-dev.json (direct grant:
    tests get tokens with user name and password; replaced on every run)
  - one user per account of common/dev_users.py, plus the "pending" person, all with
    the password KEYCLOAK_TEST_PASSWORD from .env (existing users are kept as they are,
    so their ids - the token subject - never change)

Keycloak is reached through Caddy (https://localhost:8443/auth); Caddy's local root
certificate must be exported first (scripts/export_caddy_root.ps1, see the runbook).

Usage (venv active, stack running):
    python scripts/keycloak_dev_import.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # make "common" importable

from common.config import ConfigError, load_env  # noqa: E402
from common.dev_users import PENDING, DevUser, users  # noqa: E402
from common.keycloak import ca_file  # noqa: E402

DEV_FILE = ROOT / "infra" / "keycloak" / "dev" / "freight-dev.json"
REALM = "freight"


def user_json(user: DevUser, password: str) -> dict:
    first, last = user.first_last
    return {
        "username": user.username,
        "email": user.email,
        "emailVerified": True,
        "firstName": first,
        "lastName": last,
        "enabled": True,
        "realmRoles": user.realm_roles,
        "credentials": [{"type": "password", "value": password, "temporary": False}],
    }


def admin_token(client: httpx.Client, env: dict) -> str:
    r = client.post(
        "/realms/master/protocol/openid-connect/token",
        data={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": env["KEYCLOAK_ADMIN_USER"],
            "password": env["KEYCLOAK_ADMIN_PASSWORD"],
        },
    )
    r.raise_for_status()
    return r.json()["access_token"]


def partial_import(client: httpx.Client, token: str, policy: str, **parts) -> dict:
    r = client.post(
        f"/admin/realms/{REALM}/partialImport",
        json={"ifResourceExists": policy, **parts},
        headers={"Authorization": f"Bearer {token}"},
    )
    r.raise_for_status()
    return r.json()


def main() -> int:
    try:
        env = load_env()
    except ConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    password = env["KEYCLOAK_TEST_PASSWORD"]
    extra = json.loads(DEV_FILE.read_text(encoding="utf-8"))
    accounts = [*users(with_acceptance=True), PENDING]
    try:
        with httpx.Client(base_url=env["KEYCLOAK_HOSTNAME"], verify=ca_file(), timeout=30) as c:
            token = admin_token(c, env)
            clients = partial_import(c, token, "OVERWRITE", clients=extra["clients"])
            people = partial_import(
                c, token, "SKIP", users=[user_json(u, password) for u in accounts]
            )
    except (httpx.HTTPError, FileNotFoundError) as exc:
        print(f"ERROR: Keycloak not reachable or refused: {exc}", file=sys.stderr)
        return 1
    print(f"clients: {clients['added']} added, {clients['overwritten']} replaced")
    print(f"users:   {people['added']} added, {people['skipped']} already there")
    return 0


if __name__ == "__main__":
    sys.exit(main())
