"""Shared helpers of the jobs: connections, the clock and e-mail orders."""

from __future__ import annotations

import os
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import psycopg

from common.config import load_env
from common.db import connect
from quote_api.config import load_settings
from quote_api.services import outbox

TIME_ZONE = "Europe/Berlin"


def api_connection(autocommit: bool = False) -> psycopg.Connection:
    """As api_user (quote, app, ops.email_outbox; reads ref): least privilege."""
    return connect(user="api_user", password=load_env()["API_PASSWORD"], autocommit=autocommit)


def admin_connection(dbname: str | None = None, autocommit: bool = True) -> psycopg.Connection:
    """As the admin user: only for backups, restore checks and data retention."""
    return connect(dbname=dbname, autocommit=autocommit)


def today() -> date:
    """The API's clock: API__FIXED_TODAY in test mode, else today in Berlin."""
    fixed = os.environ.get("API__FIXED_TODAY") or os.environ.get("API_FIXED_TODAY")
    if fixed:
        return date.fromisoformat(fixed)
    return now().date()


def now() -> datetime:
    return datetime.now(ZoneInfo(TIME_ZONE))


def api_options():
    """config/api.yaml (review target, office hours, time zone)."""
    return load_settings().api


def order_mail(
    conn: psycopg.Connection,
    template: str,
    recipient: str,
    payload: dict[str, Any],
    quote_no: str | None = None,
) -> None:
    """An e-mail order to a team (SALES, ANALYST, ADMIN); the mailer sends it."""
    outbox.add(conn, template, recipient, recipient, quote_no, payload)
