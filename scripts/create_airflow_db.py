"""Create Airflow's own database and login user in our Postgres (idempotent).

Airflow (phase 12) stores its DAG runs, task states and logs metadata in a database. It
gets its own database "airflow" and its own user "airflow" (password AIRFLOW_DB_PASSWORD
from .env), so it can never read or change our data; the jobs themselves connect to our
database with the component users (ingest_writer, dbt_runner, api_user).
Running it again only resets the password to the value in .env.

Usage (venv active, database container running):
    python scripts/create_airflow_db.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from psycopg import sql

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # make "common" importable

from common.config import ConfigError, load_env  # noqa: E402
from common.db import DatabaseUnavailable, connect  # noqa: E402

DB = USER = "airflow"


def main() -> int:
    try:
        password = load_env()["AIRFLOW_DB_PASSWORD"]
    except (ConfigError, KeyError):
        print("ERROR: AIRFLOW_DB_PASSWORD missing in .env (see .env.example)", file=sys.stderr)
        return 1
    try:
        with connect(autocommit=True) as conn:
            exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (USER,)).fetchone()
            verb = "ALTER" if exists else "CREATE"
            conn.execute(
                sql.SQL(verb + " ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(USER), sql.Literal(password)
                )
            )
            print(f"user {USER}: {'password updated' if exists else 'created'}")
            if conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DB,)).fetchone():
                print(f"database {DB}: exists")
            else:
                conn.execute(
                    sql.SQL("CREATE DATABASE {} OWNER {}").format(
                        sql.Identifier(DB), sql.Identifier(USER)
                    )
                )
                print(f"database {DB}: created")
            # nobody else may connect to Airflow's database
            conn.execute(
                sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(DB))
            )
    except DatabaseUnavailable as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
