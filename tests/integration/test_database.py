"""Database integration tests: structure, rules, privileges and migrations.

Needs the running database: docker compose up -d
Run: pytest -m db -v
All changes made by the tests are rolled back.
"""

import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
import pytest
import yaml
from psycopg import errors

from common.config import PROJECT_ROOT
from common.db import connect

pytestmark = pytest.mark.db

EXPECTED = yaml.safe_load(
    (Path(__file__).parent / "expected_schema.yaml").read_text(encoding="utf-8")
)
SHA = "0" * 64  # a valid SHA-256 hex value for test rows

# Two rows of the same code overlap if their half-open periods [valid_from, valid_to)
# share at least one day. daterange() is half-open by default; an empty end is open-ended.
OVERLAP_SQL = """
    SELECT a.rule_code, a.valid_from AS first_from, b.valid_from AS second_from
    FROM ref.conversion_rule a
    JOIN ref.conversion_rule b
      ON a.rule_code = b.rule_code
     AND a.valid_from < b.valid_from
     AND daterange(a.valid_from, a.valid_to) && daterange(b.valid_from, b.valid_to)
"""


def expect_error(conn: psycopg.Connection, error: type[Exception], query: str, params=None):
    """Assert that the statement fails with the given error.

    The statement runs inside a savepoint, so the failure does not break the
    surrounding test transaction.
    """
    with pytest.raises(error):
        with conn.transaction():
            conn.execute(query, params)


def insert_guest_rfq(conn: psycopg.Connection, request_id: str = "test-req-0001") -> int:
    """Insert a minimal valid guest request and return its rfq_id."""
    return conn.execute(
        "INSERT INTO quote.rfq (request_id, guest_email, pickup_plz, pickup_date, "
        "delivery_plz, service_level) "
        "VALUES (%s, 'test@example.com', '10115', current_date, '80331', 'STANDARD') "
        "RETURNING rfq_id",
        (request_id,),
    ).fetchone()[0]


# --- structure -----------------------------------------------------------------


def test_all_seven_schemas_exist(admin_db):
    rows = admin_db.execute("SELECT schema_name FROM information_schema.schemata").fetchall()
    existing = {r[0] for r in rows}
    missing = set(EXPECTED["schemas"]) - existing
    assert not missing, f"missing schemas: {sorted(missing)}"


@pytest.mark.parametrize("schema", EXPECTED["exact_schemas"])
def test_no_unexpected_tables(admin_db, schema):
    rows = admin_db.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = %s AND table_type = 'BASE TABLE'",
        (schema,),
    ).fetchall()
    actual = {f"{schema}.{r[0]}" for r in rows}
    expected = {t for t in EXPECTED["tables"] if t.startswith(f"{schema}.")}
    assert actual == expected


@pytest.mark.parametrize("table", sorted(EXPECTED["tables"]))
def test_table_columns_match_dictionary(admin_db, table):
    schema, name = table.split(".")
    rows = admin_db.execute(
        """
        SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relname = %s AND c.relkind = 'r'
          AND a.attnum > 0 AND NOT a.attisdropped
        """,
        (schema, name),
    ).fetchall()
    assert rows, f"table {table} does not exist"
    actual = {col: f"{typ}, {'not null' if notnull else 'null'}" for col, typ, notnull in rows}
    assert actual == EXPECTED["tables"][table]


# --- CHECK rules and foreign keys ------------------------------------------------


def test_check_rejects_plz_with_four_digits(admin_db):
    expect_error(
        admin_db,
        errors.CheckViolation,
        "INSERT INTO quote.rfq (request_id, guest_email, pickup_plz, pickup_date, "
        "delivery_plz, service_level) "
        "VALUES ('bad-plz', 'a@example.com', '2045', current_date, '80331', 'STANDARD')",
    )


def test_check_rejects_negative_weight(admin_db):
    rfq_id = insert_guest_rfq(admin_db)
    expect_error(
        admin_db,
        errors.CheckViolation,
        "INSERT INTO quote.rfq_line (rfq_id, line_no, quantity, packaging_code, total_weight_kg) "
        "VALUES (%s, 1, 1, 'EURO_PALLET', -1)",
        (rfq_id,),
    )


def test_check_rejects_percent_above_100(admin_db):
    expect_error(
        admin_db,
        errors.CheckViolation,
        "INSERT INTO ref.vat_rate (country, valid_from, rate) VALUES ('DE', '2026-01-01', 120)",
    )


def test_check_rejects_unknown_status(admin_db):
    expect_error(
        admin_db,
        errors.CheckViolation,
        "INSERT INTO quote.rfq (request_id, guest_email, pickup_plz, pickup_date, "
        "delivery_plz, service_level, status) "
        "VALUES ('bad-status', 'a@example.com', '10115', current_date, '80331', 'STANDARD', "
        "'UNKNOWN')",
    )


def test_check_rejects_validity_end_not_after_start(admin_db):
    expect_error(
        admin_db,
        errors.CheckViolation,
        "INSERT INTO ref.conversion_rule (rule_code, value, unit, description, valid_from, "
        "valid_to) VALUES ('TEST_FACTOR', 1, 'x', 'test', '2026-01-01', '2026-01-01')",
    )


def test_foreign_key_rejects_quote_line_without_quote(admin_db):
    expect_error(
        admin_db,
        errors.ForeignKeyViolation,
        "INSERT INTO quote.quote_line (quote_id, version, line_no, charge_code, description, "
        "basis, rate, quantity, unit, amount_eur, vat_rate) "
        "VALUES ('Q-2026-999999', 1, 1, 'BASE_FREIGHT', 'x', 'FLAT', 1, 1, 'flat', 1, 19)",
    )


# --- validity periods ------------------------------------------------------------


def test_no_overlapping_conversion_rule_periods(admin_db):
    overlaps = admin_db.execute(OVERLAP_SQL).fetchall()
    assert overlaps == [], f"overlapping validity periods: {overlaps}"


def test_overlap_check_detects_overlap_but_not_adjacent_periods(admin_db):
    admin_db.execute(
        "INSERT INTO ref.conversion_rule (rule_code, value, unit, description, valid_from, "
        "valid_to) VALUES "
        # overlapping: June 2026 is in both periods
        "('TEST_OVERLAP', 250, 'kg/m3', 'test', '2026-01-01', '2026-07-01'), "
        "('TEST_OVERLAP', 300, 'kg/m3', 'test', '2026-06-01', NULL), "
        # adjacent: the second period starts on the first day the first one no longer applies
        "('TEST_ADJACENT', 250, 'kg/m3', 'test', '2026-01-01', '2026-07-01'), "
        "('TEST_ADJACENT', 300, 'kg/m3', 'test', '2026-07-01', NULL)"
    )
    rows = admin_db.execute(
        f"SELECT rule_code FROM ({OVERLAP_SQL}) o WHERE rule_code LIKE 'TEST\\_%'"
    ).fetchall()
    assert [r[0] for r in rows] == ["TEST_OVERLAP"]


# --- quote numbers ---------------------------------------------------------------


def test_next_quote_id_format_and_sequence(admin_db):
    first = admin_db.execute("SELECT quote.next_quote_id()").fetchone()[0]
    second = admin_db.execute("SELECT quote.next_quote_id()").fetchone()[0]
    assert re.match(r"Q-\d{4}-\d{6}\Z", first)
    assert first[2:6] == str(datetime.now(ZoneInfo("Europe/Berlin")).year)
    assert int(second[-6:]) == int(first[-6:]) + 1


# --- privileges ------------------------------------------------------------------


def test_ingest_writer_can_load_but_cannot_change_bronze(user_db):
    db = user_db("ingest_writer")
    load_id = db.execute(
        "INSERT INTO ops.load_log (file_name, file_hash, source_type) "
        "VALUES ('test.csv', %s, 'CUSTOMER') RETURNING load_id",
        (SHA,),
    ).fetchone()[0]
    db.execute(
        "INSERT INTO bronze.raw_customer (customer_no, load_id, source_file, file_hash, "
        "row_number, raw_payload) VALUES ('K1', %s, 'test.csv', %s, 1, '{}')",
        (load_id, SHA),
    )
    db.execute(
        "UPDATE ops.load_log SET status = 'SUCCESS', rows_loaded = 1 WHERE load_id = %s", (load_id,)
    )
    expect_error(db, errors.InsufficientPrivilege, "UPDATE bronze.raw_customer SET name = 'x'")
    expect_error(db, errors.InsufficientPrivilege, "DELETE FROM bronze.raw_customer")


def test_report_reader_cannot_read_quote_or_ref(user_db):
    db = user_db("report_reader")
    expect_error(db, errors.InsufficientPrivilege, "SELECT * FROM quote.quote")
    expect_error(db, errors.InsufficientPrivilege, "SELECT * FROM ref.vat_rate")
    assert db.execute("SELECT has_schema_privilege('gold', 'USAGE')").fetchone()[0]


def test_api_user_can_insert_rfq_but_cannot_write_ref(user_db):
    db = user_db("api_user")
    assert insert_guest_rfq(db, "test-api-0001") > 0
    expect_error(
        db,
        errors.InsufficientPrivilege,
        "INSERT INTO ref.vat_rate (country, valid_from, rate) VALUES ('DE', '2026-01-01', 19)",
    )
    expect_error(db, errors.InsufficientPrivilege, "DELETE FROM quote.rfq")


def test_dbt_runner_builds_in_silver_as_role_transform(user_db):
    db = user_db("dbt_runner")
    db.execute("CREATE TABLE silver.test_build (id integer)")
    owner = db.execute(
        "SELECT tableowner FROM pg_tables WHERE schemaname = 'silver' AND tablename = 'test_build'"
    ).fetchone()[0]
    assert owner == "role_transform"
    # since V029 it reads the quotes for gold (phase 12), but never changes them and never
    # sees the contact data of web users
    db.execute("SELECT count(*) FROM quote.quote")
    expect_error(db, errors.InsufficientPrivilege, "DELETE FROM quote.quote")
    expect_error(db, errors.InsufficientPrivilege, "SELECT email FROM app.web_user")


# --- migrations ------------------------------------------------------------------


def _migration_history() -> list[tuple]:
    with connect() as conn:
        return conn.execute(
            "SELECT version, checksum, applied_at FROM ops.schema_migration ORDER BY version"
        ).fetchall()


def test_rerunning_migrations_applies_nothing(admin_db):
    before = _migration_history()
    result = subprocess.run(
        [sys.executable, "scripts/migrate.py"], cwd=PROJECT_ROOT, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert "Up to date" in result.stdout
    assert _migration_history() == before
