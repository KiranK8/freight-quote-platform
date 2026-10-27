"""Run the layout extractors on loaded files (bronze level 1 -> bronze.extracted_*).

For every successfully loaded file of the sources an extractor handles, and every
extractor version not yet run on it, the extractor reads the file's cells or blocks
from bronze, locates the values and writes them in ONE transaction together with an
ops.extraction_log row. A failure is logged as FAILED and the others continue.
Running again does nothing (idempotent); a new extractor version extracts again.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from types import ModuleType

import psycopg

from ingestion.extractors import contract, cost, rates, surcharge, tariff, toll
from ingestion.extractors.base import Located, blocks_from_rows, sheets_from_rows

# extractor module -> sources it reads, input kind
EXTRACTORS: dict[str, tuple[ModuleType, set[str], str]] = {
    tariff.NAME: (tariff, {"tariffs"}, "cells"),
    rates.NAME: (rates, {"rates"}, "cells"),
    surcharge.NAME: (surcharge, {"surcharges"}, "cells"),
    cost.NAME: (cost, {"costs"}, "cells"),
    toll.NAME: (toll, {"toll"}, "blocks"),
    contract.NAME: (contract, {"contracts"}, "blocks"),
}
COMMON = [
    "extraction_id",
    "item_no",
    "load_id",
    "source_file",
    "sheet",
    "source_ref",
    "refs",
    "confidence",
]


@dataclass
class ExtractResult:
    extractor: str
    file_name: str
    status: str  # SUCCESS or FAILED
    rows: int = 0
    message: str = ""


def pending(conn: psycopg.Connection, name: str, module: ModuleType, sources: set[str]):
    return conn.execute(
        """
        SELECT v.load_id, v.file_name
        FROM ops.v_file_version AS v
        WHERE v.source_name = ANY(%s)
          AND NOT EXISTS (
              SELECT 1 FROM ops.extraction_log AS e
              WHERE e.load_id = v.load_id AND e.extractor = %s
                AND e.extractor_version = %s AND e.status = 'SUCCESS')
        ORDER BY v.file_name, v.file_version
        """,
        (sorted(sources), name, module.VERSION),
    ).fetchall()


def read_input(conn: psycopg.Connection, load_id, kind: str):
    if kind == "cells":
        rows = conn.execute(
            "SELECT sheet, cell_ref, row_idx, col_idx, raw_value, value_type, number_format, "
            "merged_range FROM bronze.raw_excel_cell WHERE load_id = %s ORDER BY row_number",
            (load_id,),
        ).fetchall()
        return sheets_from_rows(rows)
    rows = conn.execute(
        "SELECT page, block_no, block_type, text, table_no, table_row, table_col "
        "FROM bronze.raw_document_block WHERE load_id = %s ORDER BY row_number",
        (load_id,),
    ).fetchall()
    return blocks_from_rows(rows)


def write_rows(
    cur: psycopg.Cursor, table: str, rows: list[Located], extraction_id, load_id, file_name: str
) -> None:
    if not rows:
        return
    value_columns = list(rows[0].values)
    columns = COMMON + value_columns
    with cur.copy(f"COPY bronze.{table} ({', '.join(columns)}) FROM STDIN") as copy:
        for item_no, row in enumerate(rows, start=1):
            copy.write_row(
                [
                    extraction_id,
                    item_no,
                    load_id,
                    file_name,
                    row.sheet,
                    row.source_ref,
                    json.dumps(row.refs),
                    row.confidence,
                    *[row.values[c] for c in value_columns],
                ]
            )


def extract_file(conn: psycopg.Connection, name: str, load_id, file_name: str) -> ExtractResult:
    module, _, kind = EXTRACTORS[name]
    try:
        located = module.extract(read_input(conn, load_id, kind))
        total = sum(len(rows) for rows in located.values())
        with conn.transaction(), conn.cursor() as cur:
            extraction_id = cur.execute(
                "INSERT INTO ops.extraction_log (load_id, extractor, extractor_version, status) "
                "VALUES (%s, %s, %s, 'STARTED') RETURNING extraction_id",
                (load_id, name, module.VERSION),
            ).fetchone()[0]
            for table, rows in located.items():
                write_rows(cur, table, rows, extraction_id, load_id, file_name)
            counts = ", ".join(f"{t}: {len(r)}" for t, r in located.items())
            cur.execute(
                "UPDATE ops.extraction_log SET status = 'SUCCESS', rows_extracted = %s, "
                "message = %s WHERE extraction_id = %s",
                (total, counts, extraction_id),
            )
        return ExtractResult(name, file_name, "SUCCESS", total)
    except Exception as exc:  # a failing extractor must not stop the others
        message = f"{type(exc).__name__}: {exc}"[:1000]
        with conn.transaction():
            conn.execute(
                "INSERT INTO ops.extraction_log (load_id, extractor, extractor_version, status, "
                "message) VALUES (%s, %s, %s, 'FAILED', %s)",
                (load_id, name, module.VERSION, message),
            )
        return ExtractResult(name, file_name, "FAILED", message=message)


def run_extract(
    conn: psycopg.Connection, names: set[str] | None = None, out: Callable[[str], None] = print
) -> list[ExtractResult]:
    results = []
    for name, (module, sources, _) in EXTRACTORS.items():
        if names and name not in names:
            continue
        for load_id, file_name in pending(conn, name, module, sources):
            result = extract_file(conn, name, load_id, file_name)
            results.append(result)
            if result.status == "FAILED":
                out(f"  FAILED {name} {file_name}: {result.message}")
    return results


def summary_lines(results: list[ExtractResult]) -> list[str]:
    head = f"{'extractor':<12}{'files':>7}{'ok':>6}{'failed':>8}{'rows':>9}"
    lines = [head, "-" * len(head)]
    for name in EXTRACTORS:
        group = [r for r in results if r.extractor == name]
        ok = sum(r.status == "SUCCESS" for r in group)
        lines.append(
            f"{name:<12}{len(group):>7}{ok:>6}{len(group) - ok:>8}{sum(r.rows for r in group):>9,}"
        )
    lines.append("(0 files = everything already extracted with the current extractor versions)")
    return lines
