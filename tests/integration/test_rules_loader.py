"""Integration tests for the business rule loader and the rule tables.

Needs the running database (marker db). Every test runs in a transaction that is always
rolled back; configuration changes are made on temporary copies of the YAML files.
Run: pytest -m db -v
"""

import importlib.util
import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest
from psycopg import errors

from common.config import CONFIG_DIR, PROJECT_ROOT
from common.rules_schema import load_rules_config

pytestmark = pytest.mark.db

# scripts/ is not a package: load the loader module from its file.
_spec = importlib.util.spec_from_file_location(
    "load_business_rules", PROJECT_ROOT / "scripts" / "load_business_rules.py"
)
loader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(loader)

# Tables the loader writes, children before parents (for emptying them).
RULE_TABLES = [spec.table for spec in reversed(loader.SPECS)]

# Versioned rule tables and the columns naming one rule ([] = all rows are one rule).
VERSIONED = {
    "ref.conversion_rule": ["rule_code"],
    "ref.margin_policy": ["service_type"],
    "ref.vat_rate": ["country"],
    "ref.service_type_rule": ["service_type"],
    "ref.history_rule": [],
}

# Lookup rule: the version valid on a day is the one with valid_from <= day < valid_to.
VAT_ON_DAY = """
    SELECT rate FROM ref.vat_rate
    WHERE country = 'DE' AND valid_from <= %(day)s AND (valid_to IS NULL OR %(day)s < valid_to)
    ORDER BY valid_from DESC LIMIT 1
"""


def load(conn, config_dir: Path = CONFIG_DIR, **options) -> tuple[int, str]:
    """Run the loader on the test connection; return exit code and printed text."""
    lines: list[str] = []
    code = loader.run(
        conn,
        load_rules_config(config_dir),
        loader.config_hash(config_dir),
        out=lines.append,
        **options,
    )
    return code, "\n".join(lines)


def copy_config(tmp_path: Path) -> Path:
    for f in CONFIG_DIR.glob("*.yaml"):
        shutil.copy(f, tmp_path)
    return tmp_path


def db_today(conn) -> date:
    return conn.execute("SELECT current_date").fetchone()[0]


def test_first_load_inserts_and_second_load_changes_nothing(admin_db):
    for table in RULE_TABLES:
        admin_db.execute(f"DELETE FROM {table}")
    expected = {t: len(rows) for t, rows in loader.desired_rows(load_rules_config()).items()}

    code, text = load(admin_db)
    assert code == 0, text
    for table, count in expected.items():
        assert admin_db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == count, table
    assert "Logged in ops.load_log as SUCCESS" in text

    code, text = load(admin_db)
    assert code == 0, text
    assert "Total: 0 new, 0 changed, 0 closed, 0 removed" in text
    assert "Logged in ops.load_log as SKIPPED_DUPLICATE" in text


def test_new_future_version_closes_the_old_one(admin_db, tmp_path):
    load(admin_db)  # make sure the current files are loaded
    switch_day = db_today(admin_db) + timedelta(days=10)
    config_dir = copy_config(tmp_path)
    path = config_dir / "business_rules.yaml"
    old = (
        "      - valid_from: 2024-01-01\n        valid_to: null\n        value: 250\n"
        "        status: ASSUMPTION\n"
    )
    new = (
        f"      - valid_from: 2024-01-01\n        valid_to: {switch_day}\n        value: 250\n"
        "        status: ASSUMPTION\n"
        "        source_note: Common groupage factor; to be confirmed by pricing\n"
        f"      - valid_from: {switch_day}\n        valid_to: null\n        value: 300\n"
        "        status: CONFIRMED\n"
    )
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")

    code, text = load(admin_db, config_dir)
    assert code == 0, text
    assert "CLOSED   CBM_TO_KG 2024-01-01" in text
    assert f"NEW      CBM_TO_KG {switch_day}" in text
    rows = admin_db.execute(
        "SELECT valid_from, valid_to, value FROM ref.conversion_rule "
        "WHERE rule_code = 'CBM_TO_KG' ORDER BY valid_from"
    ).fetchall()
    assert rows == [(date(2024, 1, 1), switch_day, 250), (switch_day, None, 300)]


def test_changing_a_version_in_use_is_refused(admin_db, tmp_path):
    load(admin_db)
    config_dir = copy_config(tmp_path)
    path = config_dir / "business_rules.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("        value: 250\n", "        value: 300\n", 1),
        encoding="utf-8",
    )

    code, text = load(admin_db, config_dir)
    assert code == 1
    assert "REFUSED" in text
    assert "value changed on a version in use" in text
    value = admin_db.execute(
        "SELECT value FROM ref.conversion_rule WHERE rule_code = 'CBM_TO_KG' "
        "AND valid_from = '2024-01-01'"
    ).fetchone()[0]
    assert value == 250


def test_history_change_is_possible_only_when_allowed(admin_db, tmp_path):
    load(admin_db)
    config_dir = copy_config(tmp_path)
    path = config_dir / "business_rules.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("        value: 250\n", "        value: 300\n", 1),
        encoding="utf-8",
    )
    code, text = load(admin_db, config_dir, allow_history_change=True)
    assert code == 0, text
    assert "WARNING: 1 change(s) to history allowed" in text


def test_dry_run_writes_nothing(admin_db):
    admin_db.execute("DELETE FROM ref.quote_terms")
    code, text = load(admin_db, dry_run=True)
    assert code == 0, text
    assert "Dry run: nothing was written." in text
    assert admin_db.execute("SELECT count(*) FROM ref.quote_terms").fetchone()[0] == 0


def test_vat_lookup_uses_the_rate_valid_on_the_day(admin_db):
    load(admin_db)
    assert admin_db.execute(VAT_ON_DAY, {"day": date(2020, 9, 1)}).fetchone()[0] == 16
    assert admin_db.execute(VAT_ON_DAY, {"day": date(2020, 6, 30)}).fetchone()[0] == 19
    assert admin_db.execute(VAT_ON_DAY, {"day": date(2021, 1, 1)}).fetchone()[0] == 19
    assert admin_db.execute(VAT_ON_DAY, {"day": db_today(admin_db)}).fetchone()[0] == 19


@pytest.mark.parametrize("table", sorted(VERSIONED))
def test_no_overlapping_periods(admin_db, table):
    load(admin_db)
    same_rule = " AND ".join(f"a.{c} = b.{c}" for c in VERSIONED[table]) or "true"
    overlaps = admin_db.execute(
        f"""
        SELECT a.valid_from, b.valid_from FROM {table} a JOIN {table} b
          ON {same_rule} AND a.valid_from < b.valid_from
         AND daterange(a.valid_from, a.valid_to) && daterange(b.valid_from, b.valid_to)
        """
    ).fetchall()
    assert overlaps == []


def test_current_rules_view_has_one_row_per_code(admin_db):
    load(admin_db)
    duplicates = admin_db.execute(
        "SELECT rule_table, rule_code, count(*) FROM ref.v_rules_current "
        "GROUP BY rule_table, rule_code HAVING count(*) > 1"
    ).fetchall()
    assert duplicates == []
    tables = {r[0] for r in admin_db.execute("SELECT DISTINCT rule_table FROM ref.v_rules_current")}
    assert tables == {
        "conversion_rule",
        "service_type_rule",
        "margin_policy",
        "vat_rate",
        "history_rule",
        "quote_settings",
        "zone_band",
    }


def test_api_user_reads_rules_and_seeds_but_cannot_change_them(user_db):
    db = user_db("api_user")
    assert db.execute("SELECT count(*) FROM ref.v_rules_current").fetchone()[0] > 0
    assert db.execute("SELECT count(*) FROM ref.charge_type").fetchone()[0] > 0
    for statement in (
        "UPDATE ref.conversion_rule SET value = 1",
        "DELETE FROM ref.charge_alias",
    ):
        with pytest.raises(errors.InsufficientPrivilege):
            with db.transaction():
                db.execute(statement)
