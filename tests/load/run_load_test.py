"""Run the load test headless and write docs/reports/phase-09-load-test.md.

20 users (5 new per second) for 2 minutes against the API container on freight_test
(raised rate limits, test clock). Target: p95 of POST /quotes below 300 ms, 0 errors
(429 answers are expected protection and are counted separately).

Usage (container running on freight_test, see docs/runbook.md):
    python -m tests.load.run_load_test [--users 20] [--minutes 2] [--host http://127.0.0.1:8000]
"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPORT = ROOT / "docs" / "reports" / "phase-09-load-test.md"
TARGET_P95_SUBMIT_MS = 300


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load test of the quote API")
    parser.add_argument("--users", type=int, default=20)
    parser.add_argument("--minutes", type=int, default=2)
    # 127.0.0.1, not localhost: on Windows localhost tries IPv6 first (about 2 s per new
    # connection), which would be measured as API time.
    parser.add_argument("--host", default="http://127.0.0.1:8000")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "load"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "locust",
                "-f",
                str(HERE / "locustfile.py"),
                "--headless",
                "-u",
                str(args.users),
                "-r",
                "5",
                "-t",
                f"{args.minutes}m",
                "--host",
                args.host,
                "--csv",
                str(prefix),
                "--only-summary",
                "--loglevel",
                "WARNING",
            ],
            check=False,
        )
        with open(f"{prefix}_stats.csv", encoding="utf-8") as f:
            stats = list(csv.DictReader(f))
        failures_file = Path(f"{prefix}_failures.csv")
        failures = (
            list(csv.DictReader(failures_file.open(encoding="utf-8")))
            if failures_file.exists()
            else []
        )
    rows = []
    submit_p95 = None
    errors = 0
    for s in stats:
        name = s["Name"]
        n, fails = int(s["Request Count"]), int(s["Failure Count"])
        if name != "Aggregated":
            errors += fails
        if name == "POST /quotes":
            submit_p95 = float(s["95%"])
        rows.append(
            f"| {name} | {n} | {fails} | {float(s['Requests/s']):.1f} | {s['50%']} | {s['95%']} "
            f"| {s['99%']} | {float(s['Max Response Time']):.0f} |"
        )
    ok = submit_p95 is not None and submit_p95 < TARGET_P95_SUBMIT_MS and errors == 0
    lines = [
        "# Phase 9 load test",
        "",
        "Written by `python -m tests.load.run_load_test` (locust, headless). "
        f"{args.users} users, {args.minutes} minutes, against `{args.host}` (API container on "
        "freight_test, test clock 2026-11-02, raised rate limits). Each user is a logged-in "
        "customer: submit 3, read a quote 3, list quotes 2, postcode lookup 4 (weights), "
        "0.5-2 s pause.",
        "",
        f"Result: **{'target met' if ok else 'target NOT met'}** - p95 of POST /quotes "
        f"{submit_p95} ms (target < {TARGET_P95_SUBMIT_MS} ms), {errors} errors.",
        "",
        "| Request | Count | Errors | Requests/s | p50 ms | p95 ms | p99 ms | Max ms |",
        "|---|---|---|---|---|---|---|---|",
        *rows,
    ]
    if failures:
        lines += ["", "## Errors", "", "| Request | Error | Count |", "|---|---|---|"]
        lines += [f"| {f['Name']} | {f['Error']} | {f['Occurrences']} |" for f in failures]
    REPORT.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    print("\n".join(lines[4:]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
