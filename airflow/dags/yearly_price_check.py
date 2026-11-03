"""yearly_price_check - 07:00 daily in November and on 1 December.

Are next year's prices complete (tariff, part load, full truck, costs, surcharges, a
contract for every customer with one today)? Missing items -> PRICE_ALERT e-mail to
sales and the admin (jobs/price_check.py; it does nothing outside 1 Nov - 1 Dec).
"""

from __future__ import annotations

from airflow.sdk import DAG
from freight_common import COMMON, job

with DAG(
    dag_id="yearly_price_check",
    schedule="0 7 * 11,12 *",
    description="Next year's prices complete before 1 January?",
    tags=["prices"],
    **COMMON,
) as dag:
    job("check_next_year", "-m jobs.price_check")
