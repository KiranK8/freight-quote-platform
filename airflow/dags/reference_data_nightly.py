"""reference_data_nightly - 02:00 every day (Europe/Berlin).

load -> extract -> dbt (silver + ref with tests, new ref.build_info) -> review queue sync
-> dbt gold (with tests) -> freshness checks -> reconciliation (only when ground truth
exists) -> close the run in ops.run_summary -> morning summary e-mail to the admin.
The steps are those of scripts/run_pipeline.py (docs/runbook.md, "Airflow").
"""

from __future__ import annotations

from airflow.sdk import DAG
from freight_common import COMMON, finish_run, job, pipeline_step

DAG_ID = "reference_data_nightly"

with DAG(
    dag_id=DAG_ID,
    schedule="0 2 * * *",
    description="Load sources, build silver/ref/gold with tests, freshness, morning summary",
    tags=["data", "nightly"],
    **COMMON,
) as dag:
    steps = [
        pipeline_step(DAG_ID, step)
        for step in ("load", "extract", "dbt", "review", "gold", "freshness", "reconcile")
    ]
    finish = finish_run(DAG_ID)
    summary = job(
        "morning_summary",
        f"-m jobs.morning_summary --dag {DAG_ID} --run-id '{{{{ run_id }}}}'",
        trigger_rule="all_done",
    )
    for before, after in zip(steps, steps[1:], strict=False):
        before >> after
    steps[-1] >> finish >> summary
