"""Smoke check of a running stack (called by scripts/smoke_test.ps1 and bootstrap.ps1).

1. Every service answers: website, API health and readiness, Keycloak, Mailpit, and
   Airflow (unless --no-airflow).
2. With --example: the worked example (acceptance request REQ-0001, customer 4711,
   4 Euro pallets Hamburg -> Munich) through the real API with a real login token; the
   STANDARD option must cost 592.76 EUR gross. This needs the API in test mode (fixed
   clock 2026-11-02, database freight_test) - smoke_test.ps1 switches it.

HTTPS is checked against Caddy's exported root certificate (certs/caddy-root.crt).
Exit code 0 = everything passed.

Usage:  python scripts/smoke_check.py [--example] [--no-airflow]
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_GROSS = "592.76"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke check of the running stack.")
    parser.add_argument("--example", action="store_true", help="also the worked example")
    parser.add_argument("--no-airflow", action="store_true", help="skip Airflow (profile core)")
    args = parser.parse_args(argv)
    env = {**dotenv_values(ROOT / ".env")}
    base = (env.get("PUBLIC_BASE_URL") or "https://localhost:8443").rstrip("/")
    ca = ROOT / "certs" / "caddy-root.crt"
    if not ca.is_file():
        print("FAIL certs/caddy-root.crt missing: run scripts\\export_caddy_root.ps1")
        return 1
    checks = [
        ("website", f"{base}/"),
        ("api health", f"{base}/api/health"),
        ("api ready", f"{base}/api/ready"),
        ("keycloak", f"{base}/auth/realms/freight/.well-known/openid-configuration"),
        ("mailpit", f"http://127.0.0.1:{env.get('MAILPIT_UI_PORT') or 8025}/readyz"),
    ]
    if not args.no_airflow:
        checks.append(
            ("airflow", f"http://127.0.0.1:{env.get('AIRFLOW_PORT') or 8081}/api/v2/version")
        )
    failed = 0
    with httpx.Client(verify=str(ca), timeout=20) as client:
        for name, url in checks:
            try:
                status = client.get(url).status_code
            except httpx.HTTPError as exc:
                status = type(exc).__name__
            ok = status == 200
            failed += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {name:<12} {status}")
        if args.example:
            failed += not worked_example(client, base, env)
    print("smoke check: " + ("passed" if not failed else f"{failed} problem(s)"))
    return 1 if failed else 0


def worked_example(client: httpx.Client, base: str, env: dict) -> bool:
    try:
        token = client.post(
            f"{base}/auth/realms/freight/protocol/openid-connect/token",
            data={
                "grant_type": "password",
                "client_id": "test-runner",
                "username": "kunde4711",
                "password": env["KEYCLOAK_TEST_PASSWORD"],
            },
        )
        token.raise_for_status()
        body = json.loads((ROOT / "tests/acceptance/requests/REQ-0001.json").read_text("utf-8"))
        body["request_id"] = str(uuid.uuid4())
        answer = client.post(
            f"{base}/api/v1/quotes",
            json=body,
            headers={"Authorization": f"Bearer {token.json()['access_token']}"},
        )
        answer.raise_for_status()
        option = next(o for o in answer.json()["options"] if o["service_level"] == "STANDARD")
    except (httpx.HTTPError, KeyError, StopIteration) as exc:
        print(f"FAIL worked example: {type(exc).__name__}: {str(exc)[:200]}")
        return False
    ok = option.get("gross_eur") == EXPECTED_GROSS
    print(
        f"{'ok  ' if ok else 'FAIL'} worked example {option.get('quote_number')}: "
        f"{option.get('gross_eur')} EUR (expected {EXPECTED_GROSS})"
    )
    return ok


if __name__ == "__main__":
    sys.exit(main())
