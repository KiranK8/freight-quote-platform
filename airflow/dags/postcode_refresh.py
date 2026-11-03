"""postcode_refresh - started by hand (e.g. quarterly).

download GeoNames DE.zip -> load into bronze -> dbt (silver + ref with tests, new build id)
-> close the run. Distances cached from the old file are recomputed on their next use
(decision 38). Runbook: "Refresh GeoNames".
"""

from __future__ import annotations

from airflow.sdk import DAG
from freight_common import COMMON, finish_run, job, pipeline_step

DAG_ID = "postcode_refresh"

with DAG(
    dag_id=DAG_ID,
    schedule=None,
    description="Download and load GeoNames, rebuild postcodes and zones",
    tags=["data", "manual"],
    **COMMON,
) as dag:
    (
        job("download", "-m jobs.geonames_download")
        >> job("load_geonames", "-m ingestion.loaders.geonames")
        >> pipeline_step(DAG_ID, "dbt")
        >> finish_run(DAG_ID)
    )
