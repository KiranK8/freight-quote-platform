"""Freshness checks after the nightly build (step "freshness" of scripts/run_pipeline.py).

Quotes are only right when the reference data is current. Checks for the API's "today":
  - ref.build_info was written in the last 26 hours (the nightly build ran)
  - the diesel index has the previous month (the diesel surcharge uses it, term 3)
  - a standard tariff, surcharges and VAT are valid today
Exit code 1 lists every problem (the task fails, the admin gets a JOB_FAILURE e-mail).

Usage:  python -m jobs.freshness
"""

from __future__ import annotations

from datetime import date

import psycopg

from jobs.common import api_connection, today

VALID_TODAY = "valid_from <= %(d)s AND (valid_to IS NULL OR valid_to > %(d)s)"


def problems(conn: psycopg.Connection, day: date) -> list[str]:
    found = []
    age = conn.execute("SELECT now() - built_at FROM ref.build_info").fetchone()
    if age is None or age[0].total_seconds() > 26 * 3600:
        found.append("ref.build_info older than 26 hours (nightly build missing)")
    previous_month = date(day.year - (day.month == 1), 12 if day.month == 1 else day.month - 1, 1)
    latest = conn.execute("SELECT max(month) FROM ref.diesel_index").fetchone()[0]
    if latest is None or latest < previous_month:
        found.append(f"diesel index: newest month {latest}, needed {previous_month:%Y-%m}")
    for label, query in {
        "standard tariff": f"SELECT count(*) FROM ref.tariff WHERE owner = 'STANDARD' "
        f"AND dq_status <> 'ERROR' AND {VALID_TODAY}",
        "surcharges": f"SELECT count(*) FROM ref.surcharge_rule WHERE {VALID_TODAY}",
        "VAT rate": f"SELECT count(*) FROM ref.vat_rate WHERE {VALID_TODAY}",
    }.items():
        if conn.execute(query, {"d": day}).fetchone()[0] == 0:
            found.append(f"no {label} valid on {day}")
    return found


def main() -> int:
    day = today()
    with api_connection() as conn:
        found = problems(conn, day)
    for p in found:
        print(f"STALE: {p}")
    print(f"freshness {day}: {'OK' if not found else f'{len(found)} problem(s)'}")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
