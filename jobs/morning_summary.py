"""Morning summary e-mail to the admin after the nightly run (reference_data_nightly).

Reports the run's status and counts of the previous day: requests, quotes shown at once,
quotes waiting for approval, approvals, accepted quotes, e-mails that failed, open review
items.

Usage:  python -m jobs.morning_summary --dag reference_data_nightly --run-id R
"""

from __future__ import annotations

import argparse
from datetime import timedelta

from jobs.common import api_connection, order_mail, today


def summary(conn, dag: str, run_id: str) -> dict:
    day = today()
    yesterday = day - timedelta(days=1)
    row = conn.execute(
        "SELECT status, files FROM ops.run_summary WHERE dag = %s AND run_id = %s",
        (dag, run_id),
    ).fetchone()
    status, files = row if row else ("UNKNOWN", 0)
    counts = conn.execute(
        """
        SELECT
          (SELECT count(*) FROM quote.rfq WHERE submitted_at::date = %(d)s),
          (SELECT count(*) FROM quote.quote WHERE version = 1 AND created_at::date = %(d)s
                                              AND shown_at IS NOT NULL
                                              AND shown_at < created_at + interval '1 minute'),
          (SELECT count(*) FROM quote.quote WHERE status = 'PENDING_APPROVAL'),
          (SELECT count(*) FROM quote.quote WHERE approved_at::date = %(d)s),
          (SELECT count(*) FROM quote.quote WHERE accepted_at::date = %(d)s),
          (SELECT count(*) FROM ops.email_outbox WHERE status = 'FAILED'),
          (SELECT count(*) FROM ops.email_outbox WHERE status = 'PENDING')
        """,
        {"d": yesterday},
    ).fetchone()
    labels = (
        "Requests yesterday / Anfragen gestern",
        "Quotes shown at once / Sofort gezeigte Angebote",
        "Waiting for approval / Warten auf Freigabe",
        "Approved yesterday / Gestern freigegeben",
        "Accepted yesterday / Gestern angenommen",
        "E-mails failed / E-Mails fehlgeschlagen",
        "E-mails waiting / E-Mails wartend",
    )
    rows = [{"label": "Files loaded / Geladene Dateien", "value": files}]
    rows += [{"label": label, "value": value} for label, value in zip(labels, counts, strict=True)]
    return {"day": day.isoformat(), "run_id": run_id, "status": status, "rows": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dag", default="reference_data_nightly")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args(argv)
    with api_connection() as conn, conn.transaction():
        payload = summary(conn, args.dag, args.run_id)
        order_mail(conn, "MORNING_SUMMARY", "ADMIN", payload)
    print(f"morning summary ordered: run {args.run_id} {payload['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
