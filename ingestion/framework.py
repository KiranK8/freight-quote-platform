"""Load framework: find source files, identify them, and load them into bronze level 1.

For every file in a catalogue folder:
1. match it to a source (no match: UNKNOWN_FILE, logged and skipped),
2. compute its SHA-256 (content seen before under any name: SKIPPED_DUPLICATE),
3. read it with the source's reader (unreadable: FAILED with the reason),
4. write all rows in ONE transaction: an ops.load_log row with the logical key and the
   next file_version, the rows (bulk COPY), status SUCCESS. If anything fails, the
   transaction is rolled back completely and a FAILED row is logged instead.
Files are never moved or changed. One failing file does not stop the others.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import psycopg

from common.config import PROJECT_ROOT
from ingestion.catalogue import Catalogue, Source
from ingestion.readers import GEONAMES_DATA_FILE, ReadResult, SourceFormatError, read_file

DATA_ROOT = PROJECT_ROOT / "data" / "raw"
METADATA_COLUMNS = ["load_id", "source_file", "file_hash", "row_number", "raw_payload"]


@dataclass
class FileResult:
    path: Path
    source_name: str | None
    status: str  # SUCCESS, SKIPPED_DUPLICATE, FAILED, UNKNOWN_FILE, DRY_RUN
    rows: int = 0
    message: str = ""
    logical_key: str | None = None
    file_version: int | None = None
    load_id: str | None = None


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def display_name(path: Path, data_root: Path) -> str:
    """Path as stored in the load log: relative to the project, else to the data root."""
    for base in (PROJECT_ROOT, data_root):
        try:
            return path.resolve().relative_to(base.resolve()).as_posix()
        except ValueError:
            continue
    return path.name


def discover(catalogue: Catalogue, data_root: Path = DATA_ROOT) -> list[tuple[Path, Source | None]]:
    """Every file in the catalogue folders with its source (None = unknown file)."""
    found: list[tuple[Path, Source | None]] = []
    for folder in catalogue.folders():
        base = data_root / folder
        if not base.is_dir():
            continue
        sources = catalogue.for_folder(folder)
        recursive = any(s.recursive for s in sources)
        files = sorted(p for p in (base.rglob("*") if recursive else base.iterdir()) if p.is_file())
        for path in files:
            if path.name.startswith(".") or path.name.lower() in {"readme.md"}:
                continue
            matches = [s for s in sources if s.match(path.name)]
            found.append((path, matches[0] if matches else None))
    return found


def _log(conn: psycopg.Connection, **values) -> str:
    columns = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    with conn.transaction():
        return conn.execute(
            f"INSERT INTO ops.load_log ({columns}, finished_ts) VALUES ({marks}, now()) "
            "RETURNING load_id",
            list(values.values()),
        ).fetchone()[0]


def _copy_rows(
    cur: psycopg.Cursor, source: Source, result: ReadResult, load_id, name: str, file_hash: str
) -> None:
    columns = result.columns + METADATA_COLUMNS
    sql = f"COPY bronze.{source.target} ({', '.join(columns)}) FROM STDIN"
    with cur.copy(sql) as copy:
        for number, (record, payload) in enumerate(
            zip(result.records, result.payloads, strict=True), start=1
        ):
            values = [record.get(c) for c in result.columns]
            payload_json = json.dumps(payload, ensure_ascii=False, default=str)
            copy.write_row([*values, load_id, name, file_hash, number, payload_json])


def load_file(
    conn: psycopg.Connection,
    path: Path,
    source: Source | None,
    data_root: Path = DATA_ROOT,
    dry_run: bool = False,
) -> FileResult:
    name = display_name(path, data_root)
    try:
        file_hash = file_sha256(path)
        size = path.stat().st_size
    except PermissionError:
        message = (
            "cannot open the file: it is open in another program or locked (close it and run again)"
        )
        if not dry_run:
            _log(
                conn,
                file_name=name,
                file_hash="0" * 64,
                source_type=source.source_type if source else "UNKNOWN",
                source_name=source.name if source else None,
                status="FAILED",
                message=message,
            )
        return FileResult(path, source.name if source else None, "FAILED", message=message)

    if source is None:
        message = "file matches no source in config/sources.yaml; skipped"
        if not dry_run:
            _log(
                conn,
                file_name=name,
                file_hash=file_hash,
                source_type="UNKNOWN",
                status="UNKNOWN_FILE",
                rows_loaded=0,
                file_size=size,
                message=message,
            )
        return FileResult(path, None, "UNKNOWN_FILE", message=message)

    key = source.key_for(path.name)
    if source.reader == "geonames_zip":
        name = f"{name}#{GEONAMES_DATA_FILE}"
    common = {
        "file_name": name,
        "file_hash": file_hash,
        "source_type": source.source_type,
        "source_name": source.name,
        "logical_key": key,
        "file_size": size,
        "number_locale": source.number_locale,
    }

    previous = conn.execute(
        "SELECT load_id, load_ts, file_name FROM ops.load_log "
        "WHERE file_hash = %s AND status = 'SUCCESS' AND source_type <> 'CONFIG'",
        (file_hash,),
    ).fetchone()
    if previous:
        message = f"same content already loaded as {previous[2]} on {previous[1]:%Y-%m-%d %H:%M}"
        if not dry_run:
            _log(conn, **common, rows_loaded=0, status="SKIPPED_DUPLICATE", message=message)
        return FileResult(path, source.name, "SKIPPED_DUPLICATE", message=message, logical_key=key)

    started = time.perf_counter()
    try:
        result = read_file(path, source)
    except SourceFormatError as exc:
        if not dry_run:
            _log(conn, **common, status="FAILED", message=str(exc)[:1000])
        return FileResult(path, source.name, "FAILED", message=str(exc), logical_key=key)
    except Exception as exc:  # any library error while reading: the file is unreadable
        message = f"cannot read the file ({type(exc).__name__}: {exc})"[:1000]
        if not dry_run:
            _log(conn, **common, status="FAILED", message=message)
        return FileResult(path, source.name, "FAILED", message=message, logical_key=key)

    if dry_run:
        return FileResult(
            path,
            source.name,
            "DRY_RUN",
            rows=len(result.records),
            message="would be loaded",
            logical_key=key,
        )

    try:
        with conn.transaction(), conn.cursor() as cur:
            version = cur.execute(
                "SELECT coalesce(max(file_version), 0) + 1 FROM ops.load_log "
                "WHERE logical_key = %s AND status = 'SUCCESS'",
                (key,),
            ).fetchone()[0]
            load_id = cur.execute(
                "INSERT INTO ops.load_log (file_name, file_hash, source_type, source_name, "
                "logical_key, file_version, file_size, number_locale, reader, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'STARTED') RETURNING load_id",
                (
                    name,
                    file_hash,
                    source.source_type,
                    source.name,
                    key,
                    version,
                    size,
                    source.number_locale,
                    result.reader,
                ),
            ).fetchone()[0]
            _copy_rows(cur, source, result, load_id, name, file_hash)
            seconds = time.perf_counter() - started
            cur.execute(
                "UPDATE ops.load_log SET status = 'SUCCESS', rows_loaded = %s, message = %s, "
                "finished_ts = now() WHERE load_id = %s",
                (len(result.records), f"{len(result.records)} rows in {seconds:.1f} s", load_id),
            )
    except psycopg.Error as exc:
        message = f"database error, nothing written: {str(exc).splitlines()[0]}"[:1000]
        _log(conn, **common, status="FAILED", message=message)
        return FileResult(path, source.name, "FAILED", message=message, logical_key=key)
    return FileResult(
        path,
        source.name,
        "SUCCESS",
        rows=len(result.records),
        logical_key=key,
        file_version=version,
        load_id=str(load_id),
    )


def run_load(
    conn: psycopg.Connection,
    catalogue: Catalogue,
    data_root: Path = DATA_ROOT,
    sources: set[str] | None = None,
    files: set[Path] | None = None,
    dry_run: bool = False,
    out: Callable[[str], None] = print,
) -> list[FileResult]:
    """Load every discovered file (optionally only some sources or files)."""
    results = []
    wanted_files = {p.resolve() for p in files} if files else None
    for path, source in discover(catalogue, data_root):
        if sources and (source is None or source.name not in sources):
            continue
        if wanted_files and path.resolve() not in wanted_files:
            continue
        result = load_file(conn, path, source, data_root, dry_run)
        results.append(result)
        if result.status in {"FAILED", "UNKNOWN_FILE"}:
            out(f"  {result.status:<17} {display_name(path, data_root)}: {result.message}")
    return results


def summary_lines(results: list[FileResult]) -> list[str]:
    """Per source: files found, loaded, skipped, failed, unknown, rows."""
    by_source: dict[str, list[FileResult]] = {}
    for r in results:
        by_source.setdefault(r.source_name or "(unknown files)", []).append(r)
    head = (
        f"{'source':<22}{'files':>6}{'loaded':>8}{'skipped':>9}{'failed':>8}"
        f"{'unknown':>9}{'rows':>10}"
    )
    lines = [head, "-" * len(head)]
    totals = [0, 0, 0, 0, 0, 0]
    for name in sorted(by_source):
        group = by_source[name]
        counts = [
            len(group),
            sum(r.status in {"SUCCESS", "DRY_RUN"} for r in group),
            sum(r.status == "SKIPPED_DUPLICATE" for r in group),
            sum(r.status == "FAILED" for r in group),
            sum(r.status == "UNKNOWN_FILE" for r in group),
            sum(r.rows for r in group),
        ]
        totals = [a + b for a, b in zip(totals, counts, strict=True)]
        lines.append(
            f"{name:<22}{counts[0]:>6}{counts[1]:>8}{counts[2]:>9}{counts[3]:>8}"
            f"{counts[4]:>9}{counts[5]:>10,}"
        )
    lines.append("-" * len(head))
    lines.append(
        f"{'total':<22}{totals[0]:>6}{totals[1]:>8}{totals[2]:>9}{totals[3]:>8}"
        f"{totals[4]:>9}{totals[5]:>10,}"
    )
    return lines
