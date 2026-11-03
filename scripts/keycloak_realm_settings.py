"""Set the e-mail settings of Keycloak's realm "freight" (phase 12, idempotent).

Keycloak imports infra/keycloak/realm-freight.json only when the realm is new, so settings
added later are applied here through the admin API on every run:

  - SMTP server: SMTP_HOST / SMTP_PORT from .env (Mailpit locally); sender = the company
    e-mail and name from config/company.yaml (MAIL_FROM overrides the address)
  - "forgot password" link on the login page (resetPasswordAllowed)
  - new self-registered accounts confirm their e-mail address (verifyEmail); the
    development users are imported as verified

Usage (venv active, stack running):
    python scripts/keycloak_realm_settings.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # make "common" importable

from common.config import ConfigError, load_company, load_env  # noqa: E402
from common.keycloak import ca_file  # noqa: E402

REALM = "freight"


def realm_settings(env: dict, company: dict) -> dict:
    return {
        "resetPasswordAllowed": True,
        "verifyEmail": True,
        "smtpServer": {
            # inside the compose network the mail server is the service "mailpit"
            "host": env.get("SMTP_HOST") or "mailpit",
            "port": str(env.get("SMTP_PORT") or "1025"),
            "from": env.get("MAIL_FROM") or company["contact_email"],
            "fromDisplayName": company["name"],
            "auth": "false",
            "ssl": "false",
            "starttls": "false",
        },
    }


def main() -> int:
    try:
        env, company = load_env(), load_company()
    except ConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    try:
        with httpx.Client(base_url=env["KEYCLOAK_HOSTNAME"], verify=ca_file(), timeout=30) as c:
            token = c.post(
                "/realms/master/protocol/openid-connect/token",
                data={
                    "grant_type": "password",
                    "client_id": "admin-cli",
                    "username": env["KEYCLOAK_ADMIN_USER"],
                    "password": env["KEYCLOAK_ADMIN_PASSWORD"],
                },
            )
            token.raise_for_status()
            headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
            c.put(
                f"/admin/realms/{REALM}", json=realm_settings(env, company), headers=headers
            ).raise_for_status()
    except (httpx.HTTPError, FileNotFoundError) as exc:
        print(f"ERROR: Keycloak not reachable or refused: {exc}", file=sys.stderr)
        return 1
    print("realm freight: SMTP, password reset and e-mail verification set")
    return 0


if __name__ == "__main__":
    sys.exit(main())
