"""Create the development users of the quote API in app.web_user (idempotent).

Phase 9 has no real login yet: in APP_ENV=dev the API takes the user id from the header
X-Dev-User and looks it up in app.web_user (decision 94). This script creates those users:

  dev-customer-4711    customer 4711 (worked example)        CUSTOMER  ACTIVE
  dev-customer-2250    customer 2250 (own price list)        CUSTOMER  ACTIVE
  dev-customer-blocked customer 4711, account blocked        CUSTOMER  BLOCKED
  dev-analyst          pricing analyst                       ANALYST   ACTIVE
  dev-admin            administrator                         ADMIN     ACTIVE

--acceptance also creates one user "dev-customer-<no>" for every customer of the
acceptance cases (tests/acceptance), so the HTTP acceptance run can log in as them.
Names are invented, e-mail addresses end in .example (reserved, never deliverable).
Running it twice changes nothing (INSERT ... ON CONFLICT DO UPDATE to the same values).

Usage (venv active):
    python scripts/seed_dev_users.py [--acceptance] [--dbname freight_test]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # make "common" importable

from common.db import DatabaseUnavailable, connect  # noqa: E402

USERS = [
    (
        "dev-customer-4711",
        "einkauf.4711@kunde.example",
        "Lena Brandt",
        "4711",
        "CUSTOMER",
        "ACTIVE",
    ),
    (
        "dev-customer-2250",
        "versand.2250@kunde.example",
        "Tobias Rehm",
        "2250",
        "CUSTOMER",
        "ACTIVE",
    ),
    (
        "dev-customer-blocked",
        "gesperrt.4711@kunde.example",
        "Jana Wilde",
        "4711",
        "CUSTOMER",
        "BLOCKED",
    ),
    ("dev-analyst", "analyst@intern.example", "Malte Sommer", None, "ANALYST", "ACTIVE"),
    ("dev-admin", "admin@intern.example", "Svenja Kroll", None, "ADMIN", "ACTIVE"),
]


def acceptance_customers() -> list[str]:
    """Customer numbers used by the acceptance cases and flows."""
    found: set[str] = set()
    for path in [ROOT / "tests" / "acceptance" / "cases.yaml"] + sorted(
        (ROOT / "tests" / "acceptance" / "flows").glob("*.yaml")
    ):
        found |= set(re.findall(r'customer_id:\s*"(\d+)"', path.read_text(encoding="utf-8")))
    return sorted(found)


def users(with_acceptance: bool) -> list[tuple]:
    rows = list(USERS)
    if with_acceptance:
        have = {r[0] for r in rows}
        for no in acceptance_customers():
            user_id = f"dev-customer-{no}"
            if user_id not in have:
                rows.append(
                    (
                        user_id,
                        f"test.{no}@kunde.example",
                        f"Testkunde {no}",
                        no,
                        "CUSTOMER",
                        "ACTIVE",
                    )
                )
    return rows


def seed(conn, rows: list[tuple]) -> int:
    changed = 0
    for user_id, email, name, customer_id, role, status in rows:
        cur = conn.execute(
            """
            INSERT INTO app.web_user (user_id, email, name, customer_id, role, status)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id) DO UPDATE SET
                email = EXCLUDED.email, name = EXCLUDED.name,
                customer_id = EXCLUDED.customer_id, role = EXCLUDED.role,
                status = EXCLUDED.status
            WHERE (app.web_user.email, app.web_user.name, app.web_user.customer_id,
                   app.web_user.role, app.web_user.status)
                  IS DISTINCT FROM (EXCLUDED.email, EXCLUDED.name, EXCLUDED.customer_id,
                                    EXCLUDED.role, EXCLUDED.status)
            """,
            (user_id, email, name, customer_id, role, status),
        )
        changed += cur.rowcount
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create the development users (idempotent).")
    parser.add_argument("--acceptance", action="store_true", help="also the acceptance customers")
    parser.add_argument("--dbname", help="database (default: POSTGRES_DB from .env)")
    args = parser.parse_args(argv)
    rows = users(args.acceptance)
    try:
        with connect(dbname=args.dbname) as conn:
            changed = seed(conn, rows)
    except DatabaseUnavailable as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"{len(rows)} development users checked, {changed} created or changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
