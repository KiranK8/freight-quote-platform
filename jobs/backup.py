"""Database backups (DAG database_backup, daily 03:00).

dump      pg_dump (custom format) of the project database and of Keycloak's database (the
          login accounts) into BACKUP_DIR/daily; on Sundays also a copy into
          BACKUP_DIR/weekly; keeps the newest 7 daily and 4 weekly files of each database
restore   (Sundays) restores the newest dump into a scratch database and compares the row
          count of every table with the live database; the scratch database is dropped

The PostgreSQL client tools must match the server major version (16): the Airflow image
installs postgresql-client-16. Runs as the admin user.

Usage:  python -m jobs.backup dump|restore-check|all [--force-restore]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from pathlib import Path

from psycopg import sql

from common.config import load_env
from jobs.common import admin_connection, now

BACKUP_DIR = Path(os.environ.get("BACKUP_DIR", "/backups"))
KEEP_DAILY, KEEP_WEEKLY = 7, 4
SCRATCH = "freight_restore_check"
SCHEMAS = ("bronze", "silver", "ref", "quote", "app", "gold", "ops")
PG_BIN = Path(os.environ.get("PG_BIN", "/usr/lib/postgresql/16/bin"))


def _tool(name: str) -> str:
    candidate = PG_BIN / name
    return str(candidate) if candidate.exists() else name


def _pg_env() -> dict[str, str]:
    env = load_env()
    return {
        **os.environ,
        "PGHOST": env["POSTGRES_HOST"],
        "PGPORT": env["POSTGRES_PORT"],
        "PGUSER": env["POSTGRES_USER"],
        "PGPASSWORD": env["POSTGRES_PASSWORD"],
    }


def dump() -> list[Path]:
    project_db = load_env()["POSTGRES_DB"]
    stamp = now()
    daily, weekly = BACKUP_DIR / "daily", BACKUP_DIR / "weekly"
    daily.mkdir(parents=True, exist_ok=True)
    written = []
    for database in (project_db, "keycloak"):
        target = daily / f"{database}-{stamp:%Y%m%d-%H%M}.dump"
        subprocess.run(
            [_tool("pg_dump"), "--format=custom", "--no-owner", f"--file={target}", database],
            env=_pg_env(),
            check=True,
        )
        if stamp.weekday() == 6:  # Sunday
            weekly.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, weekly / target.name)
        prune(daily, KEEP_DAILY, database)
        prune(weekly, KEEP_WEEKLY, database)
        print(f"backup: {target} ({target.stat().st_size / 1_048_576:.1f} MB)")
        written.append(target)
    return written


def prune(folder: Path, keep: int, database: str) -> list[Path]:
    """Delete all but the newest `keep` dumps of one database (names sort by time)."""
    if not folder.is_dir():
        return []
    files = sorted(folder.glob(f"{database}-*.dump"))
    old = files[: max(len(files) - keep, 0)]
    for f in old:
        f.unlink()
    return old


def row_counts(dbname: str | None) -> dict[str, int]:
    with admin_connection(dbname) as conn:
        tables = conn.execute(
            "SELECT schemaname, tablename FROM pg_tables WHERE schemaname = ANY(%s) ORDER BY 1, 2",
            (list(SCHEMAS),),
        ).fetchall()
        return {
            f"{s}.{t}": conn.execute(
                sql.SQL("SELECT count(*) FROM {}.{}").format(sql.Identifier(s), sql.Identifier(t))
            ).fetchone()[0]
            for s, t in tables
        }


def restore_check(dump_file: Path | None = None) -> list[str]:
    """Restore into the scratch database and compare; returns the differences."""
    files = sorted((BACKUP_DIR / "daily").glob(f"{load_env()['POSTGRES_DB']}-*.dump"))
    dump_file = dump_file or (files[-1] if files else None)
    if dump_file is None:
        raise SystemExit("restore-check: no backup found")
    with admin_connection() as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(SCRATCH)))
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(SCRATCH)))
    try:
        subprocess.run(
            [_tool("pg_restore"), "--no-owner", "--exit-on-error", f"--dbname={SCRATCH}",
             str(dump_file)],
            env=_pg_env(),
            check=True,
        )  # fmt: skip
        live, restored = row_counts(None), row_counts(SCRATCH)
    finally:
        with admin_connection() as conn:
            conn.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(SCRATCH))
            )
    differences = [
        f"{table}: live {live.get(table)} / restored {restored.get(table)}"
        for table in sorted(set(live) | set(restored))
        if live.get(table) != restored.get(table)
    ]
    print(f"restore-check {dump_file.name}: {len(live)} tables, {len(differences)} differences")
    for d in differences:
        print(f"  {d}")
    return differences


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("task", choices=["dump", "restore-check", "all"])
    parser.add_argument("--force-restore", action="store_true", help="restore check any day")
    args = parser.parse_args(argv)
    if args.task in ("dump", "all"):
        dump()
    if args.task in ("restore-check", "all"):
        if args.force_restore or now().weekday() == 6:
            if restore_check():
                return 1  # row counts differ: the task fails, the admin gets an alert
        else:
            print("restore-check: only on Sundays (use --force-restore)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
