"""Synchronise ops.review_queue with what the data pipeline found (silver.review_candidate).

One review item per entity + entity_id + reason_code (unique key, migration V014):
- a new problem is inserted (detail.origin = "data_pipeline"),
- a problem still found updates the detail and last_seen_at of its OPEN item,
- a RESOLVED item is never changed or reopened (a person decided),
- an open pipeline item no longer found (fixed in the source or by a manual decision,
  e.g. a row in seeds/customer_alias_manual.csv) is resolved automatically with a note.
Items created by other components (quote API: RFQ, QUOTE) are never touched.
Running it twice gives the same queue (idempotent).

Connects as dbt_runner (reads silver, writes ops.review_queue).

Usage (from the project root, venv active):
    python scripts/sync_review_queue.py
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # make "common" importable

from common.config import ConfigError, load_env  # noqa: E402
from common.db import DatabaseUnavailable, connect  # noqa: E402

ORIGIN = "data_pipeline"
AUTO_RESOLUTION = "No longer found by the data pipeline (fixed in the source or decided in a seed)"


@dataclass
class SyncResult:
    candidates: int
    inserted: int
    updated: int
    resolved: int
    open_items: int


def read_candidates(conn: psycopg.Connection) -> list[tuple[str, str, str, dict]]:
    return conn.execute(
        "SELECT entity, entity_id, reason_code, detail FROM silver.review_candidate "
        "ORDER BY entity, entity_id, reason_code"
    ).fetchall()


def sync(conn: psycopg.Connection, candidates: list[tuple[str, str, str, dict]]) -> SyncResult:
    """Apply the candidates to ops.review_queue in one transaction."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            "CREATE TEMP TABLE review_candidate_now (entity text, entity_id text, "
            "reason_code text, detail jsonb)"
        )
        with cur.copy("COPY review_candidate_now FROM STDIN") as copy:
            for entity, entity_id, reason, detail in candidates:
                payload = dict(detail or {}, origin=ORIGIN)
                copy.write_row([entity, entity_id, reason, json.dumps(payload, default=str)])
        inserted = cur.execute(
            """
            INSERT INTO ops.review_queue (entity, entity_id, reason_code, detail, last_seen_at)
            SELECT c.entity, c.entity_id, c.reason_code, c.detail, now()
            FROM review_candidate_now AS c
            ON CONFLICT (entity, entity_id, reason_code) DO NOTHING
            """
        ).rowcount
        updated = cur.execute(
            """
            UPDATE ops.review_queue AS q
            SET detail = c.detail, last_seen_at = now()
            FROM review_candidate_now AS c
            WHERE q.entity = c.entity AND q.entity_id = c.entity_id
              AND q.reason_code = c.reason_code AND q.resolved_at IS NULL
              AND q.detail IS DISTINCT FROM c.detail
            """
        ).rowcount
        resolved = cur.execute(
            """
            UPDATE ops.review_queue AS q
            SET resolved_at = now(), resolution = %s
            WHERE q.resolved_at IS NULL
              AND q.detail ->> 'origin' = %s
              AND NOT EXISTS (
                  SELECT 1 FROM review_candidate_now AS c
                  WHERE c.entity = q.entity AND c.entity_id = q.entity_id
                    AND c.reason_code = q.reason_code)
            """,
            (AUTO_RESOLUTION, ORIGIN),
        ).rowcount
        open_items = cur.execute(
            "SELECT count(*) FROM ops.review_queue "
            "WHERE resolved_at IS NULL AND detail ->> 'origin' = %s",
            (ORIGIN,),
        ).fetchone()[0]
        cur.execute("DROP TABLE review_candidate_now")
    return SyncResult(len(candidates), inserted, updated, resolved, open_items)


def open_by_reason(conn: psycopg.Connection) -> list[tuple[str, str, int]]:
    return conn.execute(
        "SELECT entity, reason_code, count(*) FROM ops.review_queue "
        "WHERE resolved_at IS NULL AND detail ->> 'origin' = %s GROUP BY 1, 2 ORDER BY 1, 2",
        (ORIGIN,),
    ).fetchall()


def main() -> int:
    sys.stdout.reconfigure(line_buffering=True, encoding="utf-8")
    try:
        env = load_env()
        with connect(user="dbt_runner", password=env["DBT_PASSWORD"], autocommit=True) as conn:
            result = sync(conn, read_candidates(conn))
            print(
                f"Review queue: {result.candidates} problems found; {result.inserted} new, "
                f"{result.updated} updated, {result.resolved} resolved automatically; "
                f"{result.open_items} open."
            )
            for entity, reason, n in open_by_reason(conn):
                print(f"  {entity:<10} {reason:<36} {n:>5}")
        return 0
    except (ConfigError, DatabaseUnavailable, psycopg.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
