"""quote_maintenance - every hour.

expire: open quotes past their last valid day become EXPIRED (with an event)
remind: one e-mail to the analysts for quotes waiting longer than the review target
        (only in office hours on working days, each quote once) - jobs/quote_maintenance.py
"""

from __future__ import annotations

from airflow.sdk import DAG
from freight_common import COMMON, job

with DAG(
    dag_id="quote_maintenance",
    schedule="0 * * * *",
    description="Expire quotes, remind analysts of overdue approvals",
    tags=["quotes"],
    **COMMON,
) as dag:
    job("expire", "-m jobs.quote_maintenance expire") >> job(
        "remind", "-m jobs.quote_maintenance remind"
    )
