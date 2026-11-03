"""Yearly price check (DAG yearly_price_check, daily from 1 November to 1 December).

Quotes for pickups from 1 January of next year need next year's prices before then. The
check looks at what is valid on that day: the standard tariff, part load and full truck
rates, costs, surcharges (diesel, toll), and every active customer that has a contract
today but none for next year. Anything missing -> one PRICE_ALERT e-mail to sales and
one to the admin (at most one per day: the DAG runs once a day).

Usage:  python -m jobs.price_check [--force]     (--force: also outside 1 Nov - 1 Dec)
"""

from __future__ import annotations

import argparse
from datetime import date

import psycopg

from jobs.common import api_connection, order_mail, today

VALID_ON = "valid_from <= %(d)s AND (valid_to IS NULL OR valid_to > %(d)s)"


def in_season(day: date) -> bool:
    return date(day.year, 11, 1) <= day <= date(day.year, 12, 1)


def problems(conn: psycopg.Connection, first_day: date) -> list[str]:
    checks = (
        ("Standard tariff / Standardtarif", "ref.tariff",
         "owner = 'STANDARD' AND dq_status <> 'ERROR' AND "),
        ("Part load rates / Teilladungspreise", "ref.part_load_rate", ""),
        ("Full truck rates / Komplettladungspreise", "ref.ftl_rate", ""),
        ("Cost rates / Kostensätze", "ref.cost_rate", ""),
        ("Surcharges (diesel, toll) / Zuschläge (Diesel, Maut)", "ref.surcharge_rule", ""),
    )  # fmt: skip
    found = []
    for label, table, condition in checks:
        query = f"SELECT count(*) FROM {table} WHERE {condition}{VALID_ON}"
        if conn.execute(query, {"d": first_day}).fetchone()[0] == 0:
            found.append(f"{label}: {first_day.year}")
    missing = conn.execute(
        f"""
        SELECT c.customer_no FROM ref.customer AS c
        WHERE c.is_current AND c.status = 'ACTIVE'
          AND EXISTS (SELECT 1 FROM ref.customer_contract AS k
                      WHERE k.customer_no = c.customer_no AND k.dq_status <> 'ERROR'
                        AND k.valid_from <= %(t)s AND (k.valid_to IS NULL OR k.valid_to > %(t)s))
          AND NOT EXISTS (SELECT 1 FROM ref.customer_contract AS k
                          WHERE k.customer_no = c.customer_no AND k.dq_status <> 'ERROR'
                            AND k.{VALID_ON})
        ORDER BY c.customer_no
        """,
        {"d": first_day, "t": today()},
    ).fetchall()
    if missing:
        numbers = ", ".join(r[0] for r in missing)
        found.append(
            f"Contracts / Verträge {first_day.year} missing for customers / fehlen für Kunden: "
            f"{numbers}"
        )
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="also outside 1 Nov - 1 Dec")
    args = parser.parse_args(argv)
    day = today()
    if not (args.force or in_season(day)):
        print(f"{day}: outside 1 Nov - 1 Dec, nothing to check")
        return 0
    first_day = date(day.year + 1, 1, 1)
    with api_connection() as conn, conn.transaction():
        found = problems(conn, first_day)
        if found:
            payload = {"year": first_day.year, "problems": found}
            order_mail(conn, "PRICE_ALERT", "SALES", payload)
            order_mail(conn, "PRICE_ALERT", "ADMIN", payload)
    print(f"prices for {first_day.year}: " + ("; ".join(found) if found else "complete"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
