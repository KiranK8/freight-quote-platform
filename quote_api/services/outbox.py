"""Transactional outbox (decision 97): e-mail orders in the same transaction as the change.

Written on: request received (new request), quote ready (after approval or a reprice that
shows a price), quote rejected (analyst), quote accepted (to sales). Nothing is sent in
phase 9; the phase 12 sender reads PENDING rows. The recipient is a reference - a web
user, the contact of a request (guests and customers without a login) or "SALES" -
never an e-mail address, and the payload holds no personal data.
"""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg.types.json import Jsonb


def add(
    conn: psycopg.Connection,
    template: str,
    recipient_type: str,
    recipient_ref: str,
    quote_no: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        "INSERT INTO ops.email_outbox (template, recipient_type, recipient_ref, quote_no, payload) "
        "VALUES (%s, %s, %s, %s, %s)",
        (template, recipient_type, recipient_ref, quote_no, Jsonb(payload or {})),
    )


def requester(row: dict) -> tuple[str, str]:
    """Who gets e-mails about a request: its web user, else the request's contact."""
    if row.get("user_id"):
        return "USER", row["user_id"]
    return "GUEST_REQUEST", row["request_id"]


def to_requester(
    conn: psycopg.Connection, template: str, row: dict, payload: dict[str, Any]
) -> None:
    kind, ref = requester(row)
    add(conn, template, kind, ref, row.get("quote_id"), payload)
