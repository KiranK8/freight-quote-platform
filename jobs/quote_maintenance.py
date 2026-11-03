"""Quote maintenance (DAG quote_maintenance, hourly).

expire   open quotes whose last valid day is over become EXPIRED, with an EXPIRED event
         (the same function the API uses when a quote is opened: lifecycle.expire_due)
remind   quotes waiting for approval longer than review_target_hours (working hours,
         config/api.yaml) get one ANALYST_REMINDER e-mail - only during office hours on
         working days, and each quote version only once (event REMINDER_SENT)

Usage:  python -m jobs.quote_maintenance expire|remind|all
"""

from __future__ import annotations

import argparse
from datetime import datetime
from decimal import Decimal

import psycopg

from common.contracts.validation import is_working_day
from jobs.common import api_connection, api_options, now, order_mail, today
from quote_api.services import lifecycle
from quote_api.services.worktime import working_hours


def expire(conn: psycopg.Connection) -> int:
    with conn.transaction():
        expired = lifecycle.expire_due(conn, today())
    print(f"expired: {len(expired)} quote version(s)")
    return len(expired)


def in_office_hours(moment: datetime) -> bool:
    api = api_options()
    return (
        is_working_day(moment.date(), None) and api.office_start <= moment.time() < api.office_end
    )


def remind(conn: psycopg.Connection, moment: datetime | None = None) -> int:
    """One reminder e-mail listing every newly overdue quote; returns how many."""
    moment = moment or now()
    if not in_office_hours(moment):
        print("remind: outside office hours, nothing sent")
        return 0
    api = api_options()
    target = Decimal(str(api.review_target_hours))
    rows = conn.execute(
        """
        SELECT q.quote_id, q.version, q.created_at
        FROM quote.quote AS q
        WHERE q.status = 'PENDING_APPROVAL'
          AND NOT EXISTS (
              SELECT 1 FROM quote.quote_event AS e
              WHERE e.quote_id = q.quote_id AND e.version = q.version
                AND e.event = 'REMINDER_SENT')
        ORDER BY q.created_at
        """
    ).fetchall()
    overdue = []
    for quote_id, version, created in rows:
        hours = working_hours(created, moment, api.office_start, api.office_end, api.time_zone)
        if hours > target:
            overdue.append((quote_id, version, hours))
    if not overdue:
        print("remind: no quote over the review target")
        return 0
    with conn.transaction():
        for quote_id, version, hours in overdue:
            lifecycle.event(conn, quote_id, version, "REMINDER_SENT", None, {"hours": str(hours)})
        order_mail(
            conn,
            "ANALYST_REMINDER",
            "ANALYST",
            {
                "target_hours": f"{target:g}",
                "items": [{"quote_no": q, "hours": f"{h:.1f}"} for q, _, h in overdue],
            },
        )
    print(f"remind: {len(overdue)} quote(s) in one reminder e-mail")
    return len(overdue)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("task", choices=["expire", "remind", "all"])
    args = parser.parse_args(argv)
    with api_connection() as conn:
        if args.task in ("expire", "all"):
            expire(conn)
        if args.task in ("remind", "all"):
            remind(conn)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
