"""Command line of the ingestion layer (connects as ingest_writer).

    python -m ingestion.cli load                      every file of every source
    python -m ingestion.cli load --source tariffs     one source
    python -m ingestion.cli load --file data/raw/synthetic/tariffs/customer_2238.xlsx
    python -m ingestion.cli load --dry-run            show what would be loaded
    python -m ingestion.cli extract                   run the layout extractors
    python -m ingestion.cli sources                   list the catalogue

Exit code: 0 = all files loaded or skipped, 1 = at least one file FAILED or a setup error.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import psycopg

from common.config import ConfigError, load_env
from common.db import DatabaseUnavailable, connect
from ingestion.catalogue import CatalogueError, load_catalogue
from ingestion.framework import DATA_ROOT, run_load, summary_lines


def ingest_connection() -> psycopg.Connection:
    env = load_env()
    return connect(user="ingest_writer", password=env["INGEST_PASSWORD"], autocommit=True)


def cmd_load(args: argparse.Namespace) -> int:
    catalogue = load_catalogue()
    sources = set(args.source) if args.source else None
    if sources and sources - set(catalogue.sources):
        print(
            f"ERROR: unknown source(s) {sorted(sources - set(catalogue.sources))}", file=sys.stderr
        )
        return 1
    files = {Path(f) for f in args.file} if args.file else None
    started = time.perf_counter()
    with ingest_connection() as conn:
        results = run_load(conn, catalogue, args.data_root, sources, files, args.dry_run)
    print("\n".join(summary_lines(results)))
    seconds = time.perf_counter() - started
    failed = sum(r.status == "FAILED" for r in results)
    mode = "Dry run, nothing written. " if args.dry_run else ""
    print(f"{mode}{len(results)} file(s) in {seconds:.1f} s; {failed} failed.")
    return 1 if failed else 0


def cmd_extract(args: argparse.Namespace) -> int:
    from ingestion.extract import run_extract
    from ingestion.extract import summary_lines as extract_summary

    started = time.perf_counter()
    with ingest_connection() as conn:
        results = run_extract(conn, set(args.extractor) if args.extractor else None)
    print("\n".join(extract_summary(results)))
    failed = sum(r.status == "FAILED" for r in results)
    print(
        f"{len(results)} extraction(s) in {time.perf_counter() - started:.1f} s; {failed} failed."
    )
    return 1 if failed else 0


def cmd_sources(_: argparse.Namespace) -> int:
    catalogue = load_catalogue()
    for name, s in catalogue.sources.items():
        print(f"{name:<22} {s.reader:<13} {s.folder:<22} {s.pattern:<55} -> bronze.{s.target}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m ingestion.cli", description=__doc__.split("\n")[0]
    )
    sub = parser.add_subparsers(dest="command", required=True)
    load = sub.add_parser("load", help="load source files into bronze")
    load.add_argument("--source", action="append", help="only this source (repeatable)")
    load.add_argument("--file", action="append", help="only this file (repeatable)")
    load.add_argument("--data-root", type=Path, default=DATA_ROOT, help="default: data/raw")
    load.add_argument("--dry-run", action="store_true", help="show what would be loaded")
    extract = sub.add_parser("extract", help="run the layout extractors on loaded files")
    extract.add_argument("--extractor", action="append", help="only this extractor (repeatable)")
    sub.add_parser("sources", help="list the source catalogue")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True, encoding="utf-8")
    commands = {"load": cmd_load, "extract": cmd_extract, "sources": cmd_sources}
    try:
        return commands[args.command](args)
    except (CatalogueError, ConfigError, DatabaseUnavailable, psycopg.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
