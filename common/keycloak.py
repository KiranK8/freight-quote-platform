"""Helpers for tools and tests that talk to the local HTTPS stack (phase 11).

ca_file()       Caddy's local root certificate (certs/caddy-root.crt, exported with
                scripts/export_caddy_root.ps1): Python clients verify HTTPS with it
                instead of switching verification off
password_token  a token for a development account from the "test-runner" client
                (direct grant, dev realm import only)
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CA_FILE = ROOT / "certs" / "caddy-root.crt"
BASE_URL = "https://localhost:8443"
TOKEN_PATH = "/auth/realms/freight/protocol/openid-connect/token"


def ca_file() -> str:
    path = Path(os.environ.get("FREIGHT_CA_FILE", CA_FILE))
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} is missing: export Caddy's root certificate first "
            "(powershell scripts/export_caddy_root.ps1)"
        )
    return str(path)


def password_token(username: str, password: str, base_url: str = BASE_URL) -> str:
    import httpx

    r = httpx.post(
        base_url + TOKEN_PATH,
        data={
            "grant_type": "password",
            "client_id": "test-runner",
            "username": username,
            "password": password,
            "scope": "openid",
        },
        verify=ca_file(),
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["access_token"]
