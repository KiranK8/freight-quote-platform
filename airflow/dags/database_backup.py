"""database_backup - 03:00 every day.

dump: pg_dump of the project and the Keycloak database into the backups volume; keeps 7
      daily and 4 weekly dumps (Sunday copies)
restore_check: on Sundays the newest dump is restored into a scratch database and every
      table's row count is compared with the live database (jobs/backup.py)
"""

from __future__ import annotations

from airflow.sdk import DAG
from freight_common import COMMON, job

with DAG(
    dag_id="database_backup",
    schedule="0 3 * * *",
    description="Daily dumps, weekly restore test",
    tags=["operations"],
    **COMMON,
) as dag:
    job("dump", "-m jobs.backup dump") >> job("restore_check", "-m jobs.backup restore-check")
