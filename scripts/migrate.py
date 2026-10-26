"""Database migration runner.

Applies the files sql/migrations/V###__name.sql in version order:
- each file runs in its own transaction (all or nothing),
- every applied file is recorded in ops.schema_migration with its SHA-256 checksum,
- files that were already applied are skipped,
- the runner refuses to work if an applied file was edited, renamed or deleted
  (rule: never edit an applied migration, add a new one).

Usage (from the project root, venv active):
    python scripts/migrate.py            apply all pending migrations
    python scripts/migrate.py --status   list applied and pending migrations
    python scripts/migrate.py --dry-run  show what would be applied, change nothing
"""

import argparse
import hashlib
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import psycopg

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # make "common" importable when run as a script

from common.config import ConfigError, load_env  # noqa: E402
from common.db import DatabaseUnavailable, connect  # noqa: E402

MIGRATIONS_DIR = PROJECT_ROOT / "sql" / "migrations"
FILE_PATTERN = re.compile(r"^V(\d{3})__([a-z0-9_]+)\.sql$")
# Transactions are managed by the runner, so files must not contain their own.
TRANSACTION_CONTROL = re.compile(r"^\s*(BEGIN|COMMIT|ROLLBACK)\s*;", re.IGNORECASE | re.MULTILINE)
# Any fixed number; a second runner started at the same time waits for this lock.
LOCK_KEY = 20260001

BOOTSTRAP_SQL = """
CREATE SCHEMA IF NOT EXISTS ops;
CREATE TABLE IF NOT EXISTS ops.schema_migration (
    version     integer     PRIMARY KEY CHECK (version > 0),
    name        text        NOT NULL,
    checksum    char(64)    NOT NULL CHECK (checksum ~ '^[0-9a-f]{64}$'),
    applied_at  timestamptz NOT NULL DEFAULT now(),
    applied_by  text        NOT NULL DEFAULT current_user,
    duration_ms integer     NOT NULL CHECK (duration_ms >= 0)
);
"""


class MigrationError(Exception):
    """Raised for invalid migration files, edited history or a failed migration."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    path: Path
    checksum: str
    sql: str


@dataclass(frozen=True)
class AppliedMigration:
    version: int
    name: str
    checksum: str
    applied_at: datetime


def checksum_of(text: str) -> str:
    """SHA-256 of the file text; line endings are normalised so CRLF and LF match."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def discover(directory: Path) -> list[Migration]:
    """Read and validate all migration files in the folder, sorted by version."""
    if not directory.is_dir():
        raise MigrationError(f"Migration folder not found: {directory}")
    found: dict[int, Migration] = {}
    for path in sorted(directory.glob("*.sql")):
        match = FILE_PATTERN.match(path.name)
        if not match:
            raise MigrationError(
                f"Invalid migration file name: {path.name} (expected V###__lower_case_name.sql)"
            )
        version = int(match.group(1))
        if version in found:
            raise MigrationError(
                f"Duplicate version {version:03d}: {found[version].path.name} and {path.name}"
            )
        sql = path.read_text(encoding="utf-8")
        if TRANSACTION_CONTROL.search(sql):
            raise MigrationError(
                f"{path.name} contains BEGIN/COMMIT/ROLLBACK; the runner manages transactions"
            )
        found[version] = Migration(version, match.group(2), path, checksum_of(sql), sql)
    return [found[v] for v in sorted(found)]


def read_applied(conn: psycopg.Connection) -> dict[int, AppliedMigration]:
    """Return the migrations recorded in ops.schema_migration (empty if the table is missing)."""
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('ops.schema_migration')")
        if cur.fetchone()[0] is None:
            return {}
        cur.execute(
            "SELECT version, name, checksum, applied_at FROM ops.schema_migration ORDER BY version"
        )
        return {row[0]: AppliedMigration(*row) for row in cur.fetchall()}


def find_problems(files: list[Migration], applied: dict[int, AppliedMigration]) -> list[str]:
    """Compare files with the recorded history; any problem blocks the run."""
    problems = []
    by_version = {m.version: m for m in files}
    for rec in applied.values():
        file = by_version.get(rec.version)
        if file is None:
            problems.append(
                f"V{rec.version:03d}__{rec.name}.sql was applied but the file is missing."
            )
        elif file.checksum != rec.checksum:
            problems.append(
                f"{file.path.name} was changed after it was applied (checksum differs).\n"
                "  Never edit an applied migration: restore the original file and put the "
                "change into a new migration."
            )
        elif file.name != rec.name:
            problems.append(f"{file.path.name} was renamed; it was applied as '{rec.name}'.")
    latest = max(applied, default=0)
    for file in files:
        if file.version not in applied and file.version < latest:
            problems.append(
                f"{file.path.name} is pending but older than the latest applied version "
                f"{latest:03d}. Give it a higher version number."
            )
    return problems


def print_status(files: list[Migration], applied: dict[int, AppliedMigration]) -> None:
    print(f"{'Version':<8} {'Name':<34} State")
    versions = sorted({m.version for m in files} | set(applied))
    by_version = {m.version: m for m in files}
    for version in versions:
        file, rec = by_version.get(version), applied.get(version)
        name = file.name if file else rec.name
        if rec is None:
            state = "pending"
        elif file is None:
            state = "APPLIED, FILE MISSING"
        elif file.checksum != rec.checksum:
            state = "APPLIED, FILE CHANGED"
        else:
            state = f"applied {rec.applied_at:%Y-%m-%d %H:%M}"
        print(f"{version:03d}      {name:<34} {state}")
    if not versions:
        print("(no migration files found)")


def apply(conn: psycopg.Connection, migration: Migration) -> None:
    """Run one migration and record it, in a single transaction."""
    print(f"Applying {migration.path.name} ...", end=" ", flush=True)
    start = time.perf_counter()
    try:
        with conn.transaction(), conn.cursor() as cur:
            cur.execute(migration.sql)
            duration_ms = int((time.perf_counter() - start) * 1000)
            cur.execute(
                "INSERT INTO ops.schema_migration (version, name, checksum, duration_ms) "
                "VALUES (%s, %s, %s, %s)",
                (migration.version, migration.name, migration.checksum, duration_ms),
            )
    except psycopg.Error as exc:
        print("FAILED")
        raise MigrationError(
            f"{migration.path.name} failed and was rolled back; nothing from it was applied.\n"
            f"  {type(exc).__name__}: {exc}"
        ) from exc
    print(f"ok ({duration_ms} ms)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply SQL migrations to the database.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true", help="list applied and pending migrations")
    mode.add_argument("--dry-run", action="store_true", help="show pending migrations only")
    parser.add_argument("--dir", type=Path, default=MIGRATIONS_DIR, help="migration folder")
    parser.add_argument("--database", help="database name (default: POSTGRES_DB from .env)")
    args = parser.parse_args(argv)
    # Print each line immediately, so normal output and errors appear in order.
    sys.stdout.reconfigure(line_buffering=True)

    try:
        env = load_env()
        database = args.database or env["POSTGRES_DB"]
        print(
            f"Database {database} on {env['POSTGRES_HOST']}:{env['POSTGRES_PORT']} "
            f"as {env['POSTGRES_USER']}"
        )
        files = discover(args.dir)
        with connect(dbname=database, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
            applied = read_applied(conn)
            problems = find_problems(files, applied)
            pending = [m for m in files if m.version not in applied]

            if args.status:
                print_status(files, applied)
                for problem in problems:
                    print(f"PROBLEM: {problem}")
                return 1 if problems else 0
            if problems:
                for problem in problems:
                    print(f"ERROR: {problem}", file=sys.stderr)
                print("Nothing was applied.", file=sys.stderr)
                return 1
            if args.dry_run:
                if not pending:
                    print("Dry run: nothing to apply, the database is up to date.")
                for m in pending:
                    print(f"Dry run: would apply {m.path.name}")
                return 0

            with conn.transaction():
                conn.execute(BOOTSTRAP_SQL)
            if not pending:
                print(f"Up to date: {len(applied)} migration(s) applied, nothing to do.")
                return 0
            for m in pending:
                apply(conn, m)
            print(f"Done: {len(pending)} migration(s) applied.")
            return 0
    except (ConfigError, DatabaseUnavailable, MigrationError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
