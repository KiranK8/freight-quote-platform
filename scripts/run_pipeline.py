"""Run the data pipeline end to end and record the run in ops.run_summary.

Steps (in this order):
  load       python -m ingestion.cli load          files -> bronze (ingest_writer)
  extract    python -m ingestion.cli extract       bronze cells/blocks -> bronze.extracted_*
  dbt        dbt build                             seeds, customer snapshot, silver, ref, tests
  review     python scripts/sync_review_queue.py   silver.review_candidate -> ops.review_queue
  reconcile  python scripts/reconcile_ground_truth.py   compare with data/ground_truth
             (skipped when there is no ground truth, i.e. with real data)

Usage (from the project root, venv active):
    python scripts/run_pipeline.py                     all steps
    python scripts/run_pipeline.py --from-step dbt     dbt, review, reconcile
    python scripts/run_pipeline.py --only review       one step
Exit code: 0 = every step succeeded, 1 = a step failed (later steps are not run).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import psycopg

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # make "common" importable when run as a script

from common.config import ConfigError, load_env  # noqa: E402
from common.db import DatabaseUnavailable, connect  # noqa: E402

STEPS = ["load", "extract", "dbt", "review", "reconcile"]
DAG = "data_pipeline"
PYTHON = sys.executable
GROUND_TRUTH = PROJECT_ROOT / "data" / "ground_truth"


def command(step: str) -> list[str] | None:
    dbt = str(Path(PYTHON).with_name("dbt.exe" if os.name == "nt" else "dbt"))
    project = str(PROJECT_ROOT / "dbt_project")
    return {
        "load": [PYTHON, "-m", "ingestion.cli", "load"],
        "extract": [PYTHON, "-m", "ingestion.cli", "extract"],
        "dbt": [dbt, "build", "--project-dir", project, "--profiles-dir", project],
        "review": [PYTHON, str(PROJECT_ROOT / "scripts" / "sync_review_queue.py")],
        "reconcile": [PYTHON, str(PROJECT_ROOT / "scripts" / "reconcile_ground_truth.py")],
    }[step]


def selected_steps(from_step: str | None, only: list[str] | None) -> list[str]:
    if only:
        return [s for s in STEPS if s in only]
    start = STEPS.index(from_step) if from_step else 0
    return STEPS[start:]


def run_step(step: str, env: dict[str, str]) -> tuple[str, float]:
    if step == "reconcile" and not GROUND_TRUTH.is_dir():
        print("  no data/ground_truth folder: nothing to reconcile")
        return "SKIPPED", 0.0
    started = time.perf_counter()
    result = subprocess.run(command(step), cwd=PROJECT_ROOT, env=env)
    status = "SUCCESS" if result.returncode == 0 else "FAILED"
    return status, time.perf_counter() - started


def summary_connection(env: dict[str, str]) -> psycopg.Connection:
    return connect(user="ingest_writer", password=env["INGEST_PASSWORD"], autocommit=True)


def record_build(env: dict[str, str], run_id: str) -> str:
    """After a successful dbt build: new id in ref.build_info (the quote API refreshes its
    snapshot cache when it changes, decision 99). Written as dbt_runner, owner of ref."""
    build_id = f"{run_id}-{datetime.now():%H%M%S%f}"
    with connect(user="dbt_runner", password=env["DBT_PASSWORD"], autocommit=True) as conn:
        conn.execute(
            "INSERT INTO ref.build_info (singleton, build_id, built_at, run_id) "
            "VALUES (true, %s, now(), %s) ON CONFLICT (singleton) DO UPDATE "
            "SET build_id = EXCLUDED.build_id, built_at = EXCLUDED.built_at, "
            "run_id = EXCLUDED.run_id",
            (build_id, run_id),
        )
    return build_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the data pipeline.")
    parser.add_argument("--from-step", choices=STEPS, help="start with this step")
    parser.add_argument("--only", choices=STEPS, action="append", help="run only this step")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True, encoding="utf-8")
    steps = selected_steps(args.from_step, args.only)

    try:
        dotenv = load_env()
    except ConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    env = {**os.environ, **dotenv, "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(PROJECT_ROOT)}
    run_id = datetime.now().strftime("%Y%m%dT%H%M%S")
    try:
        with summary_connection(dotenv) as conn:
            started_at = conn.execute(
                "INSERT INTO ops.run_summary (run_id, dag) VALUES (%s, %s) RETURNING started",
                (run_id, DAG),
            ).fetchone()[0]
    except (DatabaseUnavailable, psycopg.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    results: list[tuple[str, str, float]] = []
    total = time.perf_counter()
    for step in steps:
        print(f"\n=== {step} ===")
        status, seconds = run_step(step, env)
        results.append((step, status, seconds))
        if status == "FAILED":
            break
        if step == "dbt":
            print(f"  reference build id: {record_build(dotenv, run_id)} (ref.build_info)")

    failed = any(s == "FAILED" for _, s, _ in results)
    with summary_connection(dotenv) as conn:
        files, file_failures = conn.execute(
            "SELECT count(*) FILTER (WHERE status = 'SUCCESS'), "
            "count(*) FILTER (WHERE status = 'FAILED') "
            "FROM ops.load_log WHERE load_ts >= %s AND source_type <> 'CONFIG'",
            (started_at,),
        ).fetchone()
        conn.execute(
            "UPDATE ops.run_summary SET finished = now(), files = %s, failures = %s, status = %s "
            "WHERE dag = %s AND run_id = %s",
            (
                files,
                file_failures + sum(s == "FAILED" for _, s, _ in results),
                "FAILED" if failed else "SUCCESS",
                DAG,
                run_id,
            ),
        )

    print(f"\n=== pipeline run {run_id} ===")
    for step, status, seconds in results:
        print(f"  {step:<10} {status:<8} {seconds:7.1f} s")
    for step in steps[len(results) :]:
        print(f"  {step:<10} NOT RUN")
    print(
        f"  total               {time.perf_counter() - total:7.1f} s; files loaded: {files}; "
        f"result: {'FAILED' if failed else 'SUCCESS'} (ops.run_summary, dag {DAG})"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
