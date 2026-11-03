"""Create or refresh the test database freight_test (decision 102).

Tests that commit through HTTP (the running API container, parallel requests, the load
test) must never touch the development database. This script builds freight_test:
  1. drop freight_test if it exists and create it again (only this database)
  2. apply every migration (scripts/migrate.py --database freight_test)
  3. copy the data the pipeline and the API need from freight with pg_dump (inside the
     database container):
     - the dbt-built tables and views of schemas ref and silver (incl. the customer
       snapshot): structure, data, owner and grants
     - the migration-owned ref tables (rules, settings, build info): data only
     - bronze (the loaded source files, without the website's raw requests) and the load
       history ops.load_log, ops.extraction_log, ops.watermark: data only - so the nightly
       run (reference_data_nightly) works on freight_test like on freight (phase 12)
  4. create the development users (scripts/seed_dev_users.py --acceptance)
No requests, quotes, review items or e-mail orders are copied: freight_test starts empty.
Running it again gives a fresh copy (refresh after a pipeline run or a rule change).

Usage (venv active, database container running):
    python scripts/create_test_db.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # make "common" importable

from common.config import load_env, stack_name  # noqa: E402
from common.db import connect  # noqa: E402

SOURCE = "freight"
TARGET = "freight_test"


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    result = subprocess.run(cmd, capture_output=True, **kw)
    if result.returncode != 0:
        sys.stderr.write(result.stderr.decode("utf-8", "replace"))
        raise SystemExit(f"command failed: {' '.join(cmd[:6])} ...")
    return result


def relations(dbname: str, kinds: str = "rvm", schema: str = "ref") -> set[str]:
    """Tables (r), views (v) and materialized views (m) of one schema."""
    with connect(dbname=dbname) as conn:
        rows = conn.execute(
            "SELECT c.relname FROM pg_class AS c JOIN pg_namespace AS n ON n.oid = c.relnamespace "
            "WHERE n.nspname = %s AND c.relkind = ANY(%s)",
            (schema, list(kinds)),
        ).fetchall()
    return {r[0] for r in rows}


def copy(admin: str, args: list[str]) -> None:
    """pg_dump from freight piped into psql on freight_test, both inside the container."""
    container = f"{stack_name()}-db"  # the database container of this stack
    dump = run(["docker", "exec", container, "pg_dump", "-U", admin, "-d", SOURCE, *args])
    run(
        [
            "docker",
            "exec",
            "-i",
            container,
            "psql",
            "-U",
            admin,
            "-d",
            TARGET,
            "-v",
            "ON_ERROR_STOP=1",
            "-q",
        ],
        input=dump.stdout,
    )


def main() -> int:
    env = load_env()
    admin = env["POSTGRES_USER"]
    if env["POSTGRES_DB"] == TARGET:
        raise SystemExit("POSTGRES_DB in .env is the test database; refusing to copy onto itself")
    print(f"1. (re)creating database {TARGET}")
    with connect(dbname=SOURCE, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{TARGET}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{TARGET}"')

    print("2. applying migrations")
    run([sys.executable, str(ROOT / "scripts" / "migrate.py"), "--database", TARGET])

    print("3. copying reference data, silver, bronze and the load history")
    dbt_owned = sorted(relations(SOURCE) - relations(TARGET))
    silver = sorted(relations(SOURCE, schema="silver") - relations(TARGET, schema="silver"))
    migration_owned = relations(TARGET, "r")  # tables only: views need no data
    bronze = sorted(relations(TARGET, "r", "bronze") - {"raw_rfq_request"})
    copy(admin, [arg for name in dbt_owned for arg in ("-t", f"ref.{name}")])
    if silver:
        copy(admin, [arg for name in silver for arg in ("-t", f"silver.{name}")])
    history = ("ops.load_log", "ops.extraction_log", "ops.watermark")
    with connect(dbname=TARGET, autocommit=True) as conn:
        tables = ", ".join(
            [f"ref.{t}" for t in sorted(migration_owned)]
            + [f"bronze.{t}" for t in bronze]
            + list(history)
        )
        conn.execute(f"TRUNCATE {tables} CASCADE")
    copy(
        admin,
        [
            "--data-only",
            "--disable-triggers",
            *[arg for name in history for arg in ("-t", name)],
            *[arg for name in sorted(migration_owned) for arg in ("-t", f"ref.{name}")],
            *[arg for name in bronze for arg in ("-t", f"bronze.{name}")],
        ],
    )

    print("4. development users")
    run(
        [
            sys.executable,
            str(ROOT / "scripts" / "seed_dev_users.py"),
            "--acceptance",
            "--dbname",
            TARGET,
        ]
    )

    with connect(dbname=TARGET) as conn:
        counts = conn.execute(
            "SELECT (SELECT count(*) FROM ref.tariff_line), "
            "(SELECT count(*) FROM ref.postal_code), "
            "(SELECT count(*) FROM quote.quote), (SELECT build_id FROM ref.build_info), "
            "(SELECT count(*) FROM app.web_user)"
        ).fetchone()
    print(
        f"{TARGET} ready: {len(dbt_owned)} ref + {len(silver)} silver dbt relations, "
        f"{len(migration_owned)} rule tables, {len(bronze)} bronze tables copied; "
        f"{counts[0]} tariff lines, {counts[1]} postcodes, {counts[2]} quotes, "
        f"build {counts[3]}, {counts[4]} users"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
