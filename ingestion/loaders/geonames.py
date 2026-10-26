"""Load the GeoNames postcode file for Germany into bronze.raw_postal_code.

Source: https://download.geonames.org/export/zip/DE.zip (CC BY 4.0, see
docs/sources/geonames.md). The zip contains DE.txt: UTF-8, tab separated, no header,
12 columns. Every row is written unchanged as text, together with the load id, the
SHA-256 of the zip and the row position. A file that was already loaded successfully
is skipped and logged as SKIPPED_DUPLICATE.

Connects as ingest_writer (may insert into bronze and write ops.load_log only).

Usage (from the project root, venv active):
    python -m ingestion.loaders.geonames                       newest download
    python -m ingestion.loaders.geonames data/raw/geonames/2026-10-26/DE.zip
"""

import argparse
import hashlib
import json
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path

import psycopg

from common.config import PROJECT_ROOT, ConfigError, load_env
from common.db import DatabaseUnavailable, connect

SOURCE_TYPE = "POSTAL_CODE"
DOWNLOAD_DIR = PROJECT_ROOT / "data" / "raw" / "geonames"
DATA_FILE = "DE.txt"
# Column order of DE.txt (GeoNames postal code dump).
COLUMNS = (
    "country_code",
    "postal_code",
    "place_name",
    "admin_name1",
    "admin_code1",
    "admin_name2",
    "admin_code2",
    "admin_name3",
    "admin_code3",
    "latitude",
    "longitude",
    "accuracy",
)


class GeonamesFileError(Exception):
    """Raised when the zip file is missing or not in the expected format."""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def newest_download() -> Path:
    """The DE.zip in the most recent date folder under data/raw/geonames."""
    candidates = sorted(DOWNLOAD_DIR.glob("*/DE.zip"))
    if not candidates:
        raise GeonamesFileError(
            f"No DE.zip found under {DOWNLOAD_DIR}. Download it to "
            "data/raw/geonames/<YYYY-MM-DD>/DE.zip (see docs/sources/geonames.md)."
        )
    return candidates[-1]


def read_rows(zip_path: Path) -> list[list[str]]:
    """Read DE.txt from the zip; every row must have exactly 12 fields."""
    try:
        with zipfile.ZipFile(zip_path) as z:
            text = z.read(DATA_FILE).decode("utf-8")
    except (FileNotFoundError, KeyError, zipfile.BadZipFile) as exc:
        raise GeonamesFileError(f"{zip_path}: cannot read {DATA_FILE} ({exc})") from exc
    rows = [line.split("\t") for line in text.splitlines() if line]
    bad = [i for i, row in enumerate(rows, start=1) if len(row) != len(COLUMNS)]
    if bad:
        raise GeonamesFileError(
            f"{zip_path}: {len(bad)} row(s) do not have {len(COLUMNS)} columns, "
            f"first at line {bad[0]}; the file format may have changed"
        )
    return rows


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.name


def load(conn: psycopg.Connection, zip_path: Path, out: Callable[[str], None] = print) -> str:
    """Load the file into bronze unless it was loaded before. Returns the log status."""
    file_hash = file_sha256(zip_path)
    source_file = f"{_relative(zip_path)}#{DATA_FILE}"
    out(f"File:   {source_file}\nSHA256: {file_hash}")

    previous = conn.execute(
        "SELECT load_id, load_ts FROM ops.load_log "
        "WHERE file_hash = %s AND source_type = %s AND status = 'SUCCESS'",
        (file_hash, SOURCE_TYPE),
    ).fetchone()
    if previous:
        with conn.transaction():
            conn.execute(
                "INSERT INTO ops.load_log (file_name, file_hash, source_type, rows_loaded, "
                "status, message) VALUES (%s, %s, %s, 0, 'SKIPPED_DUPLICATE', %s)",
                (
                    source_file,
                    file_hash,
                    SOURCE_TYPE,
                    f"already loaded as {previous[0]} on {previous[1]:%Y-%m-%d %H:%M}",
                ),
            )
        out(f"Skipped: this file was already loaded on {previous[1]:%Y-%m-%d %H:%M}.")
        return "SKIPPED_DUPLICATE"

    rows = read_rows(zip_path)
    with conn.transaction():
        load_id = conn.execute(
            "INSERT INTO ops.load_log (file_name, file_hash, source_type, status) "
            "VALUES (%s, %s, %s, 'STARTED') RETURNING load_id",
            (source_file, file_hash, SOURCE_TYPE),
        ).fetchone()[0]

    columns = ", ".join(COLUMNS)
    copy_sql = (
        f"COPY bronze.raw_postal_code ({columns}, load_id, source_file, file_hash, "
        "row_number, raw_payload) FROM STDIN"
    )
    try:
        with conn.transaction(), conn.cursor() as cur:
            with cur.copy(copy_sql) as copy:
                for number, row in enumerate(rows, start=1):
                    payload = json.dumps(dict(zip(COLUMNS, row, strict=True)), ensure_ascii=False)
                    copy.write_row([*row, load_id, source_file, file_hash, number, payload])
            cur.execute(
                "UPDATE ops.load_log SET status = 'SUCCESS', rows_loaded = %s, message = %s "
                "WHERE load_id = %s",
                (len(rows), f"{len(rows)} rows from {DATA_FILE}", load_id),
            )
    except psycopg.Error as exc:
        with conn.transaction():
            conn.execute(
                "UPDATE ops.load_log SET status = 'FAILED', message = %s WHERE load_id = %s",
                (str(exc)[:500], load_id),
            )
        raise
    out(f"Loaded: {len(rows):,} rows into bronze.raw_postal_code (load_id {load_id}).")
    return "SUCCESS"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load GeoNames DE.zip into bronze.")
    parser.add_argument("zip_path", nargs="?", type=Path, help="default: newest download")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)
    try:
        zip_path = args.zip_path or newest_download()
        env = load_env()
        with connect(
            user="ingest_writer", password=env["INGEST_PASSWORD"], autocommit=True
        ) as conn:
            load(conn, zip_path)
        return 0
    except (GeonamesFileError, ConfigError, DatabaseUnavailable, psycopg.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
