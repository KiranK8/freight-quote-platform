"""Create the development accounts in app.web_user (idempotent).

The accounts come from common/dev_users.py (the same list the Keycloak dev import and the
tests use). At the first login with Keycloak an account is linked to its user by the
verified e-mail (quote_api/auth.py, decision 118):

  dev-customer-4711    kunde4711     customer 4711 (worked example)    CUSTOMER  ACTIVE
  dev-customer-2250    kunde2250     customer 2250 (own price list)    CUSTOMER  ACTIVE
  dev-customer-blocked gesperrt4711  customer 4711, account blocked    CUSTOMER  BLOCKED
  dev-analyst          analyst       pricing analyst                   ANALYST   ACTIVE
  dev-admin            admin         administrator                     ADMIN     ACTIVE

--acceptance also creates "dev-customer-<no>" for every customer of the acceptance cases.
The e-mail domain of the "pending" test person is linked to customer 4711
(app.customer_domain), so a new login from that domain is suggested for 4711.
--reset-pending puts the pending test person back to PENDING without a customer (it is
created PENDING at its first login anyway) - used before the end-to-end tests.
Running it twice changes nothing (INSERT ... ON CONFLICT DO UPDATE to the same values).

Usage (venv active):
    python scripts/seed_dev_users.py [--acceptance] [--dbname freight_test] [--reset-pending]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # make "common" importable

from common.db import DatabaseUnavailable, connect  # noqa: E402
from common.dev_users import CUSTOMER_DOMAINS, PENDING, DevUser, users  # noqa: E402


def seed(conn, rows: list[DevUser]) -> int:
    changed = 0
    for u in rows:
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
            (u.user_id, u.email, u.name, u.customer_id, u.role, u.status),
        )
        changed += cur.rowcount
    for domain, customer_id in CUSTOMER_DOMAINS.items():
        changed += conn.execute(
            "INSERT INTO app.customer_domain (email_domain, customer_id, approved_by, approved_at) "
            "VALUES (%s, %s, 'dev-admin', now()) ON CONFLICT (email_domain) DO NOTHING",
            (domain, customer_id),
        ).rowcount
    return changed


def reset_pending(conn) -> int:
    """The pending test person waits again (no customer, status PENDING); the account
    is kept, because earlier test runs may have made requests with it."""
    return conn.execute(
        "UPDATE app.web_user SET status = 'PENDING', customer_id = NULL, role = 'CUSTOMER' "
        "WHERE email = %s",
        (PENDING.email,),
    ).rowcount


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create the development users (idempotent).")
    parser.add_argument("--acceptance", action="store_true", help="also the acceptance customers")
    parser.add_argument("--dbname", help="database (default: POSTGRES_DB from .env)")
    parser.add_argument(
        "--reset-pending", action="store_true", help="set the pending test person back to PENDING"
    )
    args = parser.parse_args(argv)
    rows = users(args.acceptance)
    try:
        with connect(dbname=args.dbname) as conn:
            changed = seed(conn, rows)
            if args.reset_pending:
                print(f"pending test account reset: {reset_pending(conn)}")
    except DatabaseUnavailable as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"{len(rows)} development users checked, {changed} created or changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
