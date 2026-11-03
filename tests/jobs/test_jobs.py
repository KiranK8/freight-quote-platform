"""Phase 12: the scheduled jobs (jobs/) on the test database, inside rolled-back
transactions. The Airflow side (DAG import, runs) is in tests/airflow."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from common.config import load_env
from jobs import backup, freshness, price_check, quote_maintenance, retention
from tests.api.conftest import CUSTOMER_2250, app_on, body, open_test_db, submit

pytestmark = [pytest.mark.db]

BERLIN = ZoneInfo("Europe/Berlin")


@pytest.fixture
def api_stack():
    conn = open_test_db("api_user", load_env()["API_PASSWORD"])
    try:
        with app_on(conn) as client:
            yield conn, client
    finally:
        conn.close()


@pytest.fixture
def admin():
    conn = open_test_db()
    try:
        with conn.transaction(force_rollback=True):
            yield conn
    finally:
        conn.close()


def test_reminder_once_per_quote_and_only_in_office_hours(api_stack):
    conn, client = api_stack
    answer = submit(client, body(), CUSTOMER_2250)  # case 4: waits for approval
    quote = answer["options"][0]["quote_number"]
    conn.execute(
        "UPDATE quote.quote SET created_at = %s WHERE quote_id = %s",
        (datetime(2026, 11, 2, 8, 0, tzinfo=BERLIN), quote),
    )
    evening = datetime(2026, 11, 2, 19, 0, tzinfo=BERLIN)
    assert quote_maintenance.remind(conn, evening) == 0  # outside office hours
    afternoon = datetime(2026, 11, 2, 14, 0, tzinfo=BERLIN)  # 6 working hours later
    assert quote_maintenance.remind(conn, afternoon) >= 1
    order = conn.execute(
        "SELECT recipient_type, payload FROM ops.email_outbox WHERE template = 'ANALYST_REMINDER' "
        "ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert order[0] == "ANALYST" and quote in {i["quote_no"] for i in order[1]["items"]}
    assert quote_maintenance.remind(conn, afternoon + timedelta(hours=1)) == 0  # only once


def test_expire_marks_overdue_quotes(api_stack, monkeypatch):
    conn, client = api_stack
    answer = submit(client, body(), CUSTOMER_2250)
    quote = answer["options"][0]["quote_number"]
    monkeypatch.setenv("API__FIXED_TODAY", "2027-03-01")  # long after valid_until
    assert quote_maintenance.expire(conn) >= 1
    status, events = conn.execute(
        "SELECT q.status, (SELECT count(*) FROM quote.quote_event e WHERE e.quote_id = q.quote_id "
        "AND e.event = 'EXPIRED') FROM quote.quote q WHERE q.quote_id = %s ORDER BY version DESC "
        "LIMIT 1",
        (quote,),
    ).fetchone()
    assert status == "EXPIRED" and events == 1


def test_price_check_names_customers_without_next_years_contract(api_stack, monkeypatch):
    conn, _ = api_stack
    monkeypatch.setenv("API__FIXED_TODAY", "2026-11-02")
    found = price_check.problems(conn, date(2027, 1, 1))
    assert any("3935, 4800, 5136, 5804" in p for p in found)
    assert price_check.in_season(date(2026, 11, 1)) and price_check.in_season(date(2026, 12, 1))
    assert not price_check.in_season(date(2026, 12, 2))
    # 2028 has no price files at all
    assert any("Standard tariff" in p for p in price_check.problems(conn, date(2028, 1, 1)))


def test_freshness_reports_an_old_build(api_stack):
    conn, _ = api_stack
    found = freshness.problems(conn, date(2031, 1, 1))
    assert any("diesel index" in p for p in found)


def test_retention_anonymises_old_guest_requests_only(admin):
    conn = admin
    rows = conn.execute(
        "SELECT r.rfq_id FROM quote.rfq r WHERE r.user_id IS NULL AND r.customer_id IS NULL "
        "AND r.guest_email IS NOT NULL AND r.status <> 'REJECTED_INPUT' AND NOT EXISTS ("
        "SELECT 1 FROM quote.quote q WHERE q.rfq_id = r.rfq_id AND q.status = 'ACCEPTED') "
        "LIMIT 1"
    ).fetchall()
    if not rows:
        pytest.skip("no guest request in freight_test (run the E2E or API tests once)")
    rfq_id = rows[0][0]
    conn.execute(
        "UPDATE quote.rfq SET submitted_at = now() - interval '400 days' WHERE rfq_id = %s",
        (rfq_id,),
    )
    assert retention.anonymise(conn, 365, dry_run=True) >= 1
    assert retention.anonymise(conn, 365) >= 1
    row = conn.execute(
        "SELECT guest_email, guest_company, guest_token, anonymised_at IS NOT NULL "
        "FROM quote.rfq WHERE rfq_id = %s",
        (rfq_id,),
    ).fetchone()
    assert row == (retention.ANONYMOUS_EMAIL, None, None, True)
    # amounts and postcodes stay for reporting
    kept = conn.execute(
        "SELECT r.pickup_plz IS NOT NULL, bool_and(q.net_amount_eur IS NOT NULL OR "
        "q.status = 'PENDING_APPROVAL') FROM quote.rfq r JOIN quote.quote q USING (rfq_id) "
        "WHERE r.rfq_id = %s GROUP BY r.pickup_plz",
        (rfq_id,),
    ).fetchone()
    assert kept == (True, True)
    events = conn.execute(
        "SELECT count(*) FROM quote.quote_event e JOIN quote.quote q USING (quote_id, version) "
        "WHERE q.rfq_id = %s AND e.event = 'ANONYMISED'",
        (rfq_id,),
    ).fetchone()[0]
    assert events >= 1
    assert retention.anonymise(conn, 365) == 0  # never twice


def test_backup_keeps_the_newest_files(tmp_path):
    for day in range(1, 11):
        (tmp_path / f"freight-202611{day:02d}-0300.dump").write_bytes(b"x")
        (tmp_path / f"keycloak-202611{day:02d}-0300.dump").write_bytes(b"x")
    removed = backup.prune(tmp_path, 7, "freight")
    assert len(removed) == 3
    assert sorted(p.name for p in tmp_path.glob("freight-*"))[0] == "freight-20261104-0300.dump"
    assert len(list(tmp_path.glob("keycloak-*"))) == 10  # other database untouched
