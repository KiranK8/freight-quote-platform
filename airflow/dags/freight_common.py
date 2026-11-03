"""Shared settings of the platform's DAGs (phase 12).

Every task runs our own code with the project's Python (/opt/project-venv), never logic
written here: the DAG files only say WHEN and in WHICH ORDER. A task that fails after
its retries orders a JOB_FAILURE e-mail to the admin (jobs/alerts.py, via the outbox).
"""

from __future__ import annotations

import os
import subprocess
from datetime import timedelta

import pendulum
from airflow.providers.standard.operators.bash import BashOperator

PROJECT = os.environ.get("PROJECT_ROOT", "/opt/project")
PYTHON = os.environ.get("PROJECT_PYTHON", "/opt/project-venv/bin/python")
TIME_ZONE = pendulum.timezone("Europe/Berlin")
START = pendulum.datetime(2026, 11, 1, tz=TIME_ZONE)


def alert_on_failure(context) -> None:
    """After the last retry: an e-mail order to the admin (no personal data in it)."""
    ti = context["task_instance"]
    exc = context.get("exception")
    error = f"{type(exc).__name__}: {exc}" if exc else "task failed"
    subprocess.run(
        [PYTHON, "-m", "jobs.alerts", "--dag", ti.dag_id, "--task", ti.task_id,
         "--run-id", str(context.get("run_id")), "--error", error[:300]],
        cwd=PROJECT,
        check=False,
        timeout=120,
    )  # fmt: skip


DEFAULT_ARGS = {
    "owner": "data-platform",
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=20),
    "on_failure_callback": alert_on_failure,
}

COMMON = {
    "start_date": START,
    "catchup": False,
    "max_active_runs": 1,
    "default_args": DEFAULT_ARGS,
}


def job(task_id: str, command: str, **kwargs) -> BashOperator:
    """A task that runs `<project python> <command>` in the project folder."""
    return BashOperator(
        task_id=task_id,
        bash_command=f"cd {PROJECT} && {PYTHON} {command}",
        **kwargs,
    )


def pipeline_step(dag_id: str, step: str, **kwargs) -> BashOperator:
    """One step of scripts/run_pipeline.py under the DAG run's id (ops.run_summary)."""
    return job(
        step,
        f"scripts/run_pipeline.py --dag {dag_id} --run-id '{{{{ run_id }}}}' --only {step} "
        "--keep-open",
        **kwargs,
    )


def finish_run(dag_id: str) -> BashOperator:
    """Closes the run in ops.run_summary, also after a failed step (trigger rule all_done)."""
    return job(
        "finish_run",
        f"scripts/run_pipeline.py --dag {dag_id} --run-id '{{{{ run_id }}}}' --finish",
        trigger_rule="all_done",
    )
