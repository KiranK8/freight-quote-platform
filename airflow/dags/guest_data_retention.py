"""guest_data_retention - Mondays 04:00.

Guest requests older than GUEST_RETENTION_DAYS (default 365) whose quotes were not
accepted lose their contact data; amounts stay for reporting (jobs/retention.py,
docs/security.md).
"""

from __future__ import annotations

from airflow.sdk import DAG
from freight_common import COMMON, job

with DAG(
    dag_id="guest_data_retention",
    schedule="0 4 * * 1",
    description="Anonymise old guest contact data",
    tags=["privacy"],
    **COMMON,
) as dag:
    job("anonymise", "-m jobs.retention")
