"""Guest data retention (DAG guest_data_retention, weekly; docs/security.md).

Guest requests whose quotes were not accepted lose their contact data after
GUEST_RETENTION_DAYS (default 365) days: company, e-mail, phone, addresses, reference and
remarks of the request, and the raw request body in bronze. Postcodes, goods, dates and
all amounts stay, so reports keep their numbers. The guest link stops working (the token
is removed). The request gets anonymised_at and every quote an ANONYMISED event.
Accepted quotes are kept complete (business records; their retention follows the
commercial retention periods, an open question).

Runs as the admin user: bronze is otherwise append-only.

Usage:  python -m jobs.retention [--days N] [--dry-run]
"""

from __future__ import annotations

import argparse
import os

import psycopg

from jobs.common import admin_connection
from quote_api.services import lifecycle

ANONYMOUS_EMAIL = "anonymised@example.invalid"

DUE = """
SELECT r.rfq_id, r.request_id
FROM quote.rfq AS r
WHERE r.user_id IS NULL AND r.customer_id IS NULL
  AND r.anonymised_at IS NULL
  AND r.submitted_at < now() - make_interval(days => %(days)s)
  AND NOT EXISTS (SELECT 1 FROM quote.quote AS q
                  WHERE q.rfq_id = r.rfq_id AND q.status = 'ACCEPTED')
ORDER BY r.rfq_id
"""


def anonymise(conn: psycopg.Connection, days: int, dry_run: bool = False) -> int:
    due = conn.execute(DUE, {"days": days}).fetchall()
    if dry_run or not due:
        return len(due)
    with conn.transaction():
        for rfq_id, request_id in due:
            conn.execute(
                """
                UPDATE quote.rfq SET
                    guest_company = NULL, guest_email = %s, guest_phone = NULL,
                    customer_reference = NULL, notes = NULL,
                    pickup_company = NULL, pickup_street = NULL,
                    delivery_company = NULL, delivery_street = NULL,
                    guest_token = NULL, anonymised_at = now()
                WHERE rfq_id = %s
                """,
                (ANONYMOUS_EMAIL, rfq_id),
            )
            conn.execute("UPDATE quote.quote SET public_token = NULL WHERE rfq_id = %s", (rfq_id,))
            conn.execute(
                "UPDATE bronze.raw_rfq_request SET body = '{}'::jsonb, raw_payload = '{}'::jsonb, "
                "user_agent = NULL, client_ip_hash = NULL WHERE request_id = %s",
                (request_id,),
            )
            for quote_id, version in conn.execute(
                "SELECT quote_id, version FROM quote.quote WHERE rfq_id = %s", (rfq_id,)
            ).fetchall():
                lifecycle.event(conn, quote_id, version, "ANONYMISED", None, {"days": days})
    return len(due)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--days", type=int, default=int(os.environ.get("GUEST_RETENTION_DAYS", 365))
    )
    parser.add_argument("--dry-run", action="store_true", help="only count")
    args = parser.parse_args(argv)
    with admin_connection(autocommit=False) as conn:
        count = anonymise(conn, args.days, args.dry_run)
        conn.commit()
    verb = "would be anonymised" if args.dry_run else "anonymised"
    print(f"guest requests older than {args.days} days, not accepted: {count} {verb}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
