"""E-mail alert to the admin when a scheduled job failed (Airflow failure callback).

Usage:  python -m jobs.alerts --dag D --task T --run-id R --error "short text"
The error text is cut to 300 characters; it must not contain personal data (the callback
passes the exception type and message of the failed task).
"""

from __future__ import annotations

import argparse

from jobs.common import api_connection, order_mail


def job_failure(dag: str, task: str, run_id: str, error: str) -> None:
    with api_connection(autocommit=True) as conn:
        order_mail(
            conn,
            "JOB_FAILURE",
            "ADMIN",
            {"dag": dag, "task": task, "run_id": run_id, "error": error[:300]},
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dag", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--error", default="")
    args = parser.parse_args(argv)
    job_failure(args.dag, args.task, args.run_id, args.error)
    print(f"alert ordered: {args.dag}/{args.task}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
