"""Phase 12: the reporting layer as Power BI sees it (user report_reader, development
database after "dbt build"). The model tests themselves run in dbt (models/gold/_gold.yml,
tests/assert_gold_*.sql)."""

from __future__ import annotations

import psycopg
import pytest

from common.config import load_env
from common.db import DatabaseUnavailable, connect

pytestmark = [pytest.mark.gold, pytest.mark.db]

TABLES = (
    "dim_date", "dim_customer", "dim_lane", "dim_service", "dim_charge_type", "dim_status",
    "dim_channel", "fact_rfq", "fact_quote", "fact_quote_line", "fact_review_item",
    "fact_shipment", "fact_invoice", "kpi_daily_requests", "kpi_time_to_quote",
    "kpi_approval_rate", "kpi_win_rate", "kpi_margin_by_lane_service", "kpi_history_deviation",
    "kpi_invoice_differences",
)  # fmt: skip


@pytest.fixture(scope="module")
def reader():
    try:
        conn = connect(user="report_reader", password=load_env()["REPORT_PASSWORD"],
                       autocommit=True)  # fmt: skip
    except DatabaseUnavailable as exc:
        pytest.skip(str(exc).splitlines()[0])
    with conn:
        if conn.execute("SELECT to_regclass('gold.fact_quote')").fetchone()[0] is None:
            pytest.skip("gold not built yet (python scripts/run_pipeline.py --only gold)")
        yield conn


@pytest.mark.parametrize("table", TABLES)
def test_report_reader_reads_every_gold_table(reader, table):
    reader.execute(f"SELECT * FROM gold.{table} LIMIT 1")


@pytest.mark.parametrize("table", ["quote.quote", "quote.rfq", "app.web_user", "ref.customer",
                                   "silver.shipment", "ops.email_outbox"])  # fmt: skip
def test_report_reader_reads_nothing_else(reader, table):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        reader.execute(f"SELECT 1 FROM {table} LIMIT 1")


def test_every_dimension_has_an_unknown_row(reader):
    for dim, key in (("dim_date", "date_key"), ("dim_customer", "customer_key"),
                     ("dim_lane", "lane_key"), ("dim_service", "service_key"),
                     ("dim_charge_type", "charge_type_key"), ("dim_status", "status_key"),
                     ("dim_channel", "channel_key")):  # fmt: skip
        assert (
            reader.execute(f"SELECT count(*) FROM gold.{dim} WHERE {key} = -1").fetchone()[0] == 1
        )


def test_win_rate_counts_only_decided_requests(reader):
    rows = reader.execute(
        "SELECT won, lost, win_rate_pct FROM gold.kpi_win_rate WHERE won + lost > 0"
    ).fetchall()
    for won, lost, rate in rows:
        assert float(rate) == pytest.approx(round(100 * won / (won + lost), 1))
