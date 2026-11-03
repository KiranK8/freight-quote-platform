"""Send the due e-mail orders of ops.email_outbox.

One order at a time: the row is locked (FOR UPDATE SKIP LOCKED, so two mailers never take
the same row), the e-mail is sent, and the row is marked SENT in the same transaction.
A failed attempt waits longer each time (1, 2, 4, 8 minutes); after the last attempt the
row is FAILED with the error in last_error. Logs and last_error never contain an e-mail
address or other personal data.
"""

from __future__ import annotations

import logging
import re
import smtplib
from datetime import date, datetime
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import psycopg
from psycopg.rows import dict_row

from mailer.config import MailerSettings
from mailer.render import render
from quote_api.config import Settings
from quote_api.documents import store as documents
from quote_api.services import views

log = logging.getLogger("mailer")

_ADDRESS = re.compile(r"[^@\s<>\"']+@[^@\s<>\"']+")
TEAM = {"SALES": "sales_email", "ANALYST": "analyst_email", "ADMIN": "admin_email"}


class NoRecipient(Exception):
    """The order has no address any more (guest data anonymised, account removed)."""


def _safe_error(exc: Exception) -> str:
    return _ADDRESS.sub("<address>", f"{type(exc).__name__}: {exc}")[:300]


def _company(conn: psycopg.Connection, today: date) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute(
            "SELECT name, street, plz, city, email, phone FROM ref.company_profile "
            "WHERE valid_from <= %s ORDER BY valid_from DESC LIMIT 1",
            (today,),
        ).fetchone()
    return row or {
        "name": "",
        "street": None,
        "plz": None,
        "city": None,
        "email": None,
        "phone": None,
    }


def _request(conn: psycopg.Connection, quote_no: str | None, request_id: str | None) -> dict | None:
    """The request behind an order (by its quote, else by its request id)."""
    with conn.cursor(row_factory=dict_row) as cur:
        if quote_no:
            return cur.execute(
                "SELECT q.quote_id, q.version, q.service_level, q.status, q.gross_amount_eur, "
                "q.valid_until, r.* FROM quote.quote q JOIN quote.rfq r USING (rfq_id) "
                "WHERE q.quote_id = %s ORDER BY q.version DESC LIMIT 1",
                (quote_no,),
            ).fetchone()
        if request_id:
            return cur.execute(
                "SELECT NULL::text AS quote_id, r.* FROM quote.rfq r WHERE r.request_id = %s",
                (request_id,),
            ).fetchone()
    return None


def _recipient(
    conn: psycopg.Connection, order: dict, request: dict | None, mail: MailerSettings
) -> tuple[str, str]:
    """(address, language) of the order's recipient."""
    kind, ref = order["recipient_type"], order["recipient_ref"]
    if kind in TEAM:
        return getattr(mail, TEAM[kind]), "de"
    language = (request or {}).get("language") or "de"
    if kind == "USER":
        row = conn.execute("SELECT email FROM app.web_user WHERE user_id = %s", (ref,)).fetchone()
        if row and row[0]:
            return str(row[0]), language
    elif kind == "GUEST_REQUEST" and request and not request.get("anonymised_at"):
        if request.get("guest_email"):
            return str(request["guest_email"]), language
    raise NoRecipient("no recipient address")


def _link(order: dict, request: dict | None, base: str) -> str:
    if order["recipient_type"] == "GUEST_REQUEST" and request and request.get("guest_token"):
        return f"{base}/guest/{request['guest_token']}"
    if request and request.get("quote_id"):
        return f"{base}/quotes/{request['quote_id']}"
    return f"{base}/quotes"


def _route(request: dict | None) -> str:
    if not request:
        return ""
    start = f"{request['pickup_plz']} {request.get('pickup_city') or ''}".strip()
    end = f"{request['delivery_plz']} {request.get('delivery_city') or ''}".strip()
    return f"{start} → {end}"


def context(
    conn: psycopg.Connection,
    order: dict,
    mail: MailerSettings,
    api: Settings,
    today: date,
) -> tuple[dict[str, Any], str, dict | None]:
    """Template values, recipient address and the request of one order."""
    payload = dict(order["payload"] or {})
    request = _request(conn, order["quote_no"], payload.get("request_id"))
    address, language = _recipient(conn, order, request, mail)
    base = mail.public_base_url.rstrip("/")
    values: dict[str, Any] = {
        **payload,
        "lang": language,
        "company": _company(conn, today),
        "base_url": base,
        "link": _link(order, request, base),
        "route": _route(request),
        "quote_no": order["quote_no"] or "",
        "reference": (request or {}).get("customer_reference") or "",
        "review_hours": f"{api.api.review_target_hours:g}",
    }
    if request:
        values.setdefault("version", request.get("version"))
        values["gross"] = payload.get("gross_eur") or request.get("gross_amount_eur")
        values["valid_until"] = _as_date(payload.get("valid_until")) or request.get("valid_until")
        values["pickup_date"] = _as_date(payload.get("pickup_date")) or request.get("pickup_date")
        values.setdefault("customer_id", request.get("customer_id"))
        values.setdefault("service_level", request.get("service_level"))
        values.setdefault("request_id", request.get("request_id"))
    if order["template"] == "REQUEST_RECEIVED":
        shown = conn.execute(
            "SELECT count(*) FROM quote.quote q JOIN quote.rfq r USING (rfq_id) "
            "WHERE r.request_id = %s AND q.status IN ('SHOWN', 'APPROVED')",
            (values.get("request_id"),),
        ).fetchone()[0]
        values["priced"] = shown > 0
    if order["template"] == "MORNING_SUMMARY":
        values["day"] = _as_date(payload.get("day")) or today
    return values, address, request


def _as_date(value: Any) -> date | None:
    if isinstance(value, str) and value:
        return date.fromisoformat(value[:10])
    return value if isinstance(value, date) else None


def message(
    conn: psycopg.Connection,
    order: dict,
    mail: MailerSettings,
    api: Settings,
    today: date,
) -> EmailMessage:
    values, address, request = context(conn, order, mail, api, today)
    rendered = render(order["template"], values)
    company = values["company"]
    sender = mail.mail_from or company.get("email") or mail.admin_email
    msg = EmailMessage()
    msg["Subject"] = rendered.subject
    msg["From"] = formataddr((company.get("name") or "", sender))
    msg["To"] = address
    msg["Message-ID"] = make_msgid(idstring=f"outbox-{order['id']}")
    msg["X-Outbox-Id"] = str(order["id"])  # lets tests and support find the order
    msg.set_content(rendered.text)
    msg.add_alternative(rendered.html, subtype="html")
    if order["template"] == "QUOTE_ACCEPTED_SALES" and order["quote_no"]:
        row = views.latest(conn, order["quote_no"])
        if row is not None:
            pdf = documents.get(
                conn,
                row,
                "pdf",
                "de",
                Path(api.api.documents.folder),
                None,
                today,
                record_event=False,
            )
            msg.add_attachment(
                pdf.content, maintype="application", subtype="pdf", filename=pdf.filename
            )
    return msg


def send_due(
    conn: psycopg.Connection,
    mail: MailerSettings,
    api: Settings,
    today: date,
    smtp_factory=None,
) -> dict[str, int]:
    """Send every due order (at most mailer_batch_size); counts per outcome."""
    counts = {"sent": 0, "retry": 0, "failed": 0}
    factory = smtp_factory or (lambda: smtplib.SMTP(mail.smtp_host, mail.smtp_port, timeout=15))
    for _ in range(mail.mailer_batch_size):
        with conn.transaction():
            with conn.cursor(row_factory=dict_row) as cur:
                order = cur.execute(
                    "SELECT * FROM ops.email_outbox WHERE status = 'PENDING' "
                    "AND next_attempt_at <= now() ORDER BY next_attempt_at, id "
                    "LIMIT 1 FOR UPDATE SKIP LOCKED"
                ).fetchone()
            if order is None:
                break
            try:
                # a savepoint: a database error while building keeps the row lockable
                with conn.transaction():
                    msg = message(conn, order, mail, api, today)
                with factory() as smtp:
                    smtp.send_message(msg)
            except NoRecipient as exc:
                _fail(conn, order, str(exc), final=True)
                counts["failed"] += 1
                log.warning("order %s %s: no recipient", order["id"], order["template"])
                continue
            except Exception as exc:  # noqa: BLE001 - every error counts as one attempt
                final = order["attempts"] + 1 >= mail.mailer_max_attempts
                _fail(conn, order, _safe_error(exc), final=final)
                counts["failed" if final else "retry"] += 1
                log.warning(
                    "order %s %s: attempt %s failed (%s)",
                    order["id"],
                    order["template"],
                    order["attempts"] + 1,
                    type(exc).__name__,
                )
                continue
            conn.execute(
                "UPDATE ops.email_outbox SET status = 'SENT', sent_at = now(), "
                "attempts = attempts + 1, last_error = NULL WHERE id = %s",
                (order["id"],),
            )
            counts["sent"] += 1
            log.info("order %s %s sent", order["id"], order["template"])
    return counts


def _fail(conn: psycopg.Connection, order: dict, error: str, *, final: bool) -> None:
    attempts = order["attempts"] + 1
    conn.execute(
        "UPDATE ops.email_outbox SET attempts = %s, last_error = %s, "
        "status = CASE WHEN %s THEN 'FAILED' ELSE 'PENDING' END, "
        "next_attempt_at = now() + make_interval(mins => %s) WHERE id = %s",
        (attempts, error, final, 2 ** (attempts - 1), order["id"]),
    )


def today_for(api: Settings) -> date:
    """The API's clock: a fixed day in test mode, else today in the office time zone."""
    if api.api.fixed_today is not None:
        return api.api.fixed_today
    return datetime.now(ZoneInfo(api.api.time_zone)).date()
