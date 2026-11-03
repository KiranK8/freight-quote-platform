"""Phase 12: the e-mail sender (mailer/) on the test database, as api_user.

The API writes orders (ops.email_outbox); send_due renders and sends them. SMTP is a fake
here (Mailpit is checked by the end-to-end tests). Everything runs inside the rolled-back
transaction of tests.api.conftest.app_on.
"""

from __future__ import annotations

import smtplib
from datetime import date
from email.message import EmailMessage

import pytest

from common.config import load_env
from mailer.config import MailerSettings
from mailer.render import render
from mailer.send import send_due
from quote_api.documents.store import Document
from tests.api.conftest import (
    CUSTOMER_4711,
    TODAY,
    api_settings,
    app_on,
    body,
    open_test_db,
    submit,
)

pytestmark = [pytest.mark.mail, pytest.mark.db]

MAIL = MailerSettings(
    _env_file=None,
    smtp_host="smtp.invalid",
    sales_email="sales@example.com",
    analyst_email="analysts@example.com",
    admin_email="admin@example.com",
    public_base_url="https://localhost:8443",
)
TEMPLATES = (
    "REQUEST_RECEIVED",
    "QUOTE_READY",
    "QUOTE_REJECTED",
    "QUOTE_ACCEPTED_SALES",
    "ANALYST_REMINDER",
    "MORNING_SUMMARY",
    "JOB_FAILURE",
    "PRICE_ALERT",
)


class FakeSMTP:
    def __init__(self, sent: list[EmailMessage], fail: Exception | None = None):
        self.sent, self.fail = sent, fail

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def send_message(self, msg: EmailMessage) -> None:
        if self.fail:
            raise self.fail
        self.sent.append(msg)


@pytest.fixture
def stack():
    """(connection as api_user, API test client) in one rolled-back transaction; orders
    left by earlier end-to-end runs are marked sent first, so only this test's count."""
    conn = open_test_db("api_user", load_env()["API_PASSWORD"])
    try:
        with app_on(conn) as client:
            conn.execute(
                "UPDATE ops.email_outbox SET status = 'SENT', sent_at = now() "
                "WHERE status = 'PENDING'"
            )
            yield conn, client
    finally:
        conn.close()


def run(conn, sent, fail=None):
    return send_due(conn, MAIL, api_settings(), TODAY, smtp_factory=lambda: FakeSMTP(sent, fail))


def text_of(msg: EmailMessage) -> str:
    return msg.get_body(("plain",)).get_content()


def html_of(msg: EmailMessage) -> str:
    return msg.get_body(("html",)).get_content()


@pytest.mark.parametrize("template", TEMPLATES)
@pytest.mark.parametrize("lang", ["de", "en"])
def test_every_template_renders_in_both_languages(template, lang):
    company = {"name": "Testfirma", "street": "Weg 1", "plz": "10115", "city": "Berlin",
               "email": "info@example.com", "phone": None}  # fmt: skip
    values = {
        "lang": lang, "company": company, "base_url": "https://localhost:8443",
        "link": "https://localhost:8443/quotes/Q-2026-000001",
        "route": "20457 Hamburg → 80331 München",
        "quote_no": "Q-2026-000001", "reference": "R-1", "review_hours": "4", "priced": True,
        "request_id": "abc", "gross": "592.76", "valid_until": date(2026, 11, 10), "version": 1,
        "customer_message": "Bitte Maße prüfen", "customer_id": "4711", "service_level": "STANDARD",
        "pickup_date": date(2026, 11, 10), "items": [{"quote_no": "Q-2026-000001", "hours": "5.2"}],
        "target_hours": "4", "day": date(2026, 11, 2), "run_id": "run-1", "status": "SUCCESS",
        "rows": [{"label": "Quotes", "value": 3}], "dag": "quote_maintenance", "task": "expire",
        "error": "RuntimeError", "year": 2027, "problems": ["Groupage tariff 2027 missing"],
    }  # fmt: skip
    out = render(template, values)
    assert out.subject and "{{" not in out.subject + out.text + out.html
    assert "Testfirma" in out.html and "Testfirma" in out.text
    assert ("automatically" in out.text) == (lang == "en")


def test_request_received_in_the_requesters_language(stack):
    conn, client = stack
    answer = client.post(
        "/api/v1/quotes", json=body(), headers={**CUSTOMER_4711, "Accept-Language": "en"}
    )
    assert answer.status_code == 201, answer.text
    sent: list[EmailMessage] = []
    assert run(conn, sent)["sent"] == 1
    msg = sent[0]
    assert msg["Subject"].startswith("Your freight request")
    assert msg["To"].endswith("@kunde.example")
    assert "https://localhost:8443/quotes/Q-" in text_of(msg)
    assert "20457" in text_of(msg) and "Muster" not in msg["To"]


def test_guest_gets_the_private_link_in_german(stack):
    conn, client = stack
    guest = body("REQ-0003")
    assert client.post("/api/v1/quotes", json=guest).status_code == 201
    sent: list[EmailMessage] = []
    run(conn, sent)
    msg = sent[0]
    assert msg["Subject"].startswith("Ihre Frachtanfrage")
    token = conn.execute(
        "SELECT guest_token FROM quote.rfq WHERE request_id = %s", (guest["request_id"],)
    ).fetchone()[0]
    assert f"https://localhost:8443/guest/{token}" in text_of(msg)
    assert msg["To"] == guest["guest"]["email"]


def test_accepted_quote_goes_to_sales_with_the_pdf(stack, monkeypatch):
    conn, client = stack
    answer = submit(client, body(), CUSTOMER_4711)
    quote = answer["options"][0]["quote_number"]
    accept = client.post(f"/api/v1/quotes/{quote}/accept", json={"option": "STANDARD"},
                         headers=CUSTOMER_4711)  # fmt: skip
    assert accept.status_code == 200, accept.text
    # the PDF is made by WeasyPrint in the container; here a stand-in of the stored file
    monkeypatch.setattr(
        "mailer.send.documents.get",
        lambda *a, **k: Document(b"%PDF-1.7 test", f"{quote}-v1-de.pdf", "application/pdf", False),
    )
    sent: list[EmailMessage] = []
    run(conn, sent)
    sales = [m for m in sent if m["To"] == "sales@example.com"]
    assert len(sales) == 1
    assert sales[0]["Subject"].startswith(f"Angebot angenommen: {quote}")
    attachments = list(sales[0].iter_attachments())
    assert [a.get_filename() for a in attachments] == [f"{quote}-v1-de.pdf"]
    assert "592,76 EUR" in text_of(sales[0])


def test_retries_with_backoff_then_failed_without_personal_data(stack):
    conn, client = stack
    submit(client, body(), CUSTOMER_4711)
    refused = smtplib.SMTPRecipientsRefused({"einkauf.4711@kunde.example": (550, b"no mailbox")})
    for attempt in range(1, 6):
        counts = run(conn, [], refused)
        assert counts == {"sent": 0, "retry": int(attempt < 5), "failed": int(attempt == 5)}
        row = conn.execute(
            "SELECT status, attempts, last_error, next_attempt_at > now() FROM ops.email_outbox "
            "WHERE template = 'REQUEST_RECEIVED' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert row[1] == attempt and row[3] is True  # waits before the next attempt
        assert "@" not in row[2] and "SMTPRecipientsRefused" in row[2]
        conn.execute("UPDATE ops.email_outbox SET next_attempt_at = now() WHERE status = 'PENDING'")
    assert row[0] == "FAILED"


def test_never_sent_twice(stack):
    conn, client = stack
    submit(client, body(), CUSTOMER_4711)
    first: list[EmailMessage] = []
    assert run(conn, first)["sent"] == 1
    again: list[EmailMessage] = []
    assert run(conn, again) == {"sent": 0, "retry": 0, "failed": 0} and again == []


def test_anonymised_guest_gets_nothing(stack):
    conn, client = stack
    guest = body("REQ-0003")
    client.post("/api/v1/quotes", json=guest)
    conn.execute(
        "UPDATE quote.rfq SET anonymised_at = now() WHERE request_id = %s", (guest["request_id"],)
    )
    assert run(conn, [])["failed"] == 1
