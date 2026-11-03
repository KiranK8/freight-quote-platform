"""Phase 12: the DAGs load in the real Airflow image without errors, with the agreed
schedules and settings, and without cycles. Runs a short script inside the running
scheduler container (docker compose --profile ops up -d).

The single runs of every DAG ("airflow dags test" on freight_test) are documented in
docs/learning/phase-12.md; they take minutes and are not part of pytest.
"""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from common.config import stack_name

pytestmark = [pytest.mark.airflow]

CONTAINER = f"{stack_name()}-airflow-scheduler"
EXPECTED = {
    "reference_data_nightly": "0 2 * * *",
    "quote_maintenance": "0 * * * *",
    "database_backup": "0 3 * * *",
    "yearly_price_check": "0 7 * 11,12 *",
    "guest_data_retention": "0 4 * * 1",
    "postcode_refresh": None,
}

CHECK = r"""
import json
import sys
sys.path.insert(0, "/opt/airflow/dags")  # as Airflow does for its own processes
from airflow.dag_processing.dagbag import DagBag
bag = DagBag()  # examples are off (AIRFLOW__CORE__LOAD_EXAMPLES)
out = {"errors": {k: str(v)[:300] for k, v in bag.import_errors.items()}, "dags": {}}
for dag_id, dag in bag.dags.items():
    dag.check_cycle() if hasattr(dag, "check_cycle") else None
    args = dag.default_args
    out["dags"][dag_id] = {
        "schedule": dag.schedule,  # None: started by hand
        "catchup": dag.catchup,
        "max_active_runs": dag.max_active_runs,
        "timezone": str(dag.timezone),
        "retries": args.get("retries"),
        "callback": bool(args.get("on_failure_callback")),
        "tasks": sorted(t.task_id for t in dag.tasks),
        "roots": sorted(t.task_id for t in dag.roots),
    }
print("RESULT" + json.dumps(out))
"""


@pytest.fixture(scope="module")
def dags() -> dict:
    if not shutil.which("docker"):
        pytest.skip("docker not available")
    run = subprocess.run(
        ["docker", "exec", CONTAINER, "python", "-c", CHECK],
        capture_output=True, text=True, timeout=300, check=False,
    )  # fmt: skip
    if run.returncode != 0 and "No such container" in run.stderr:
        pytest.skip("Airflow is not running (docker compose --profile ops up -d)")
    line = next((x for x in run.stdout.splitlines() if x.startswith("RESULT")), None)
    assert line, run.stdout[-2000:] + run.stderr[-2000:]
    return json.loads(line[len("RESULT") :])


def test_no_import_errors(dags):
    assert dags["errors"] == {}


def test_every_dag_with_its_schedule(dags):
    assert set(dags["dags"]) == set(EXPECTED)
    for dag_id, schedule in EXPECTED.items():
        assert dags["dags"][dag_id]["schedule"] == schedule, dag_id


@pytest.mark.parametrize("dag_id", sorted(EXPECTED))
def test_safe_defaults(dags, dag_id):
    dag = dags["dags"][dag_id]
    assert dag["catchup"] is False and dag["max_active_runs"] == 1
    assert dag["retries"] == 2 and dag["callback"] is True
    assert "Europe/Berlin" in dag["timezone"]


def test_nightly_order(dags):
    nightly = dags["dags"]["reference_data_nightly"]
    assert nightly["roots"] == ["load"]  # one chain, starting with the load
    assert {"dbt", "gold", "freshness", "finish_run", "morning_summary"} <= set(nightly["tasks"])
