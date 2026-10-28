"""Phase 6 scenarios: versions, duplicates, failures, unknown and locked files, idempotent
runs, review queue sync, parsing rules and grants (marker db).

Every test works on temporary copies of source files in its own data root and runs in a
transaction that is rolled back (fixture admin_db), so the real load history is untouched.
"""

import contextlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from common.config import PROJECT_ROOT, load_env
from ingestion import cli, framework
from ingestion.catalogue import load_catalogue
from ingestion.framework import run_load

pytestmark = pytest.mark.db

RAW = PROJECT_ROOT / "data" / "raw"
SYNTHETIC = RAW / "synthetic"

_spec = importlib.util.spec_from_file_location(
    "sync_review_queue", PROJECT_ROOT / "scripts" / "sync_review_queue.py"
)
review = importlib.util.module_from_spec(_spec)
sys.modules["sync_review_queue"] = review  # dataclasses need the module registered
_spec.loader.exec_module(review)


@pytest.fixture
def catalogue():
    return load_catalogue()


def data_root(tmp_path: Path, files: dict[str, bytes]) -> Path:
    """A data root with the given files (relative path -> content)."""
    root = tmp_path / "raw"
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return root


def real(rel: str) -> bytes:
    path = SYNTHETIC / rel
    if not path.is_file():
        pytest.skip(f"{path} not found: run python -m data_generator.cli generate")
    return path.read_bytes()


def changed_copy(content: bytes) -> bytes:
    """The same file with one value corrected: the last digit of the last line."""
    text = content.decode("utf-8")
    head, last = text.rstrip("\r\n").rsplit("\r\n", 1)
    i = max(i for i, ch in enumerate(last) if ch.isdigit())
    last = last[:i] + str((int(last[i]) + 1) % 10) + last[i + 1 :]
    return (head + "\r\n" + last + "\r\n").encode("utf-8")


def statuses(results) -> dict[str, str]:
    return {r.path.name: r.status for r in results}


# --- versions and duplicates --------------------------------------------------------------


def test_redelivered_corrected_file_becomes_the_new_version_and_the_old_stays(
    admin_db, tmp_path, catalogue
):
    original = real("shipments/shipments_2025-05.csv")
    root = data_root(
        tmp_path, {"synthetic/shipments/shipments_2025-05.csv": changed_copy(original)}
    )
    results = run_load(admin_db, catalogue, root, out=lambda _: None)
    assert statuses(results) == {"shipments_2025-05.csv": "SUCCESS"}
    versions = admin_db.execute(
        "SELECT file_version, is_latest FROM ops.v_file_version "
        "WHERE logical_key = 'shipments:2025-05' ORDER BY file_version"
    ).fetchall()
    assert versions == [(1, False), (2, True)]
    rows_per_version = admin_db.execute(
        "SELECT v.file_version, count(*) FROM bronze.raw_shipment_history AS b "
        "JOIN ops.v_file_version AS v USING (load_id) WHERE v.logical_key = 'shipments:2025-05' "
        "GROUP BY 1 ORDER BY 1"
    ).fetchall()
    assert len(rows_per_version) == 2 and rows_per_version[0][1] == rows_per_version[1][1]


def test_identical_file_under_another_name_is_skipped(admin_db, tmp_path, catalogue):
    content = real("invoices/invoices_2026-01.csv")
    root = data_root(tmp_path, {"synthetic/invoices/invoices_2099-01.csv": content})
    results = run_load(admin_db, catalogue, root, out=lambda _: None)
    assert statuses(results) == {"invoices_2099-01.csv": "SKIPPED_DUPLICATE"}
    assert (
        "already loaded as data/raw/synthetic/invoices/invoices_2026-01.csv" in results[0].message
    )


def test_second_run_changes_nothing(admin_db, tmp_path, catalogue):
    root = data_root(
        tmp_path,
        {
            "synthetic/invoices/invoices_2099-02.csv": changed_copy(
                real("invoices/invoices_2026-02.csv")
            )
        },
    )
    first = run_load(admin_db, catalogue, root, out=lambda _: None)
    count = admin_db.execute("SELECT count(*) FROM bronze.raw_invoice").fetchone()[0]
    second = run_load(admin_db, catalogue, root, out=lambda _: None)
    assert [r.status for r in first] == ["SUCCESS"]
    assert [r.status for r in second] == ["SKIPPED_DUPLICATE"]
    assert admin_db.execute("SELECT count(*) FROM bronze.raw_invoice").fetchone()[0] == count


# --- failures --------------------------------------------------------------------------------


def test_corrupt_xlsx_fails_the_others_still_load_and_exit_code_is_non_zero(
    admin_db, tmp_path, monkeypatch
):
    good = changed_copy(real("invoices/invoices_2026-03.csv"))
    root = data_root(
        tmp_path,
        {
            "synthetic/tariffs/customer_9999.xlsx": b"this is not an Excel file",
            "synthetic/invoices/invoices_2099-03.csv": good,
        },
    )
    monkeypatch.setattr(cli, "ingest_connection", lambda: contextlib.nullcontext(admin_db))
    exit_code = cli.main(["load", "--data-root", str(root)])
    assert exit_code == 1
    rows = dict(admin_db.execute(
        "SELECT file_name, status FROM ops.load_log WHERE file_name LIKE %s OR file_name LIKE %s",
        ("%customer_9999.xlsx", "%invoices_2099-03.csv"),
    ).fetchall())  # fmt: skip
    assert sorted(rows.values()) == ["FAILED", "SUCCESS"]
    message = admin_db.execute(
        "SELECT message FROM ops.load_log WHERE file_name LIKE '%customer_9999.xlsx'"
    ).fetchone()[0]
    assert "not a readable Excel file" in message
    assert admin_db.execute(
        "SELECT count(*) FROM bronze.raw_excel_cell WHERE source_file LIKE '%customer_9999.xlsx'"
    ).fetchone()[0] == 0  # fmt: skip


def test_unknown_file_is_logged_and_skipped(admin_db, tmp_path, catalogue):
    root = data_root(tmp_path, {"synthetic/shipments/notes_from_dispatch.txt": b"call back Monday"})
    results = run_load(admin_db, catalogue, root, out=lambda _: None)
    assert statuses(results) == {"notes_from_dispatch.txt": "UNKNOWN_FILE"}
    status, source_type = admin_db.execute(
        "SELECT status, source_type FROM ops.load_log "
        "WHERE file_name LIKE '%notes_from_dispatch.txt'"
    ).fetchone()
    assert (status, source_type) == ("UNKNOWN_FILE", "UNKNOWN")


def test_open_or_locked_file_gives_a_clear_message(admin_db, tmp_path, catalogue, monkeypatch):
    root = data_root(tmp_path, {"synthetic/invoices/invoices_2099-04.csv": b"x"})

    def locked(_path):
        raise PermissionError(13, "The process cannot access the file")

    monkeypatch.setattr(framework, "file_sha256", locked)
    results = run_load(admin_db, catalogue, root, out=lambda _: None)
    assert results[0].status == "FAILED"
    assert "open in another program or locked" in results[0].message


# --- review queue -------------------------------------------------------------------------------


def test_review_queue_sync_twice_gives_no_duplicates_and_resolved_stays_resolved(admin_db):
    candidates = [
        ("SHIPMENT", "TEST-SN-1", "WEIGHT_ZERO", {"file": "test.csv"}),
        ("SHIPMENT", "TEST-SN-2", "TO_PLZ_UNKNOWN", {"file": "test.csv"}),
    ]
    first = review.sync(admin_db, candidates)
    second = review.sync(admin_db, candidates)
    assert first.inserted == 2 and second.inserted == 0
    count = admin_db.execute(
        "SELECT count(*) FROM ops.review_queue WHERE entity_id LIKE 'TEST-SN-%'"
    ).fetchone()[0]
    assert count == 2
    admin_db.execute(
        "UPDATE ops.review_queue SET resolved_at = now(), resolution = 'checked by phone' "
        "WHERE entity_id = 'TEST-SN-1'"
    )
    review.sync(admin_db, candidates)
    resolution = admin_db.execute(
        "SELECT resolution FROM ops.review_queue WHERE entity_id = 'TEST-SN-1'"
    ).fetchone()[0]
    assert resolution == "checked by phone"
    review.sync(admin_db, candidates[:1])  # TEST-SN-2 no longer found
    resolved = admin_db.execute(
        "SELECT resolved_at IS NOT NULL FROM ops.review_queue WHERE entity_id = 'TEST-SN-2'"
    ).fetchone()[0]
    assert resolved


# --- interpretation rules (dbt macros and models) ---------------------------------------------


def dbt(*args: str) -> subprocess.CompletedProcess:
    env = {**load_env(), "PYTHONIOENCODING": "utf-8", "PATH": str(Path(sys.executable).parent)}
    project = str(PROJECT_ROOT / "dbt_project")
    exe = shutil.which("dbt", path=str(Path(sys.executable).parent))
    return subprocess.run(
        [exe, *args, "--project-dir", project, "--profiles-dir", project],
        cwd=PROJECT_ROOT, env={**__import__("os").environ, **env}, capture_output=True,
        text=True, encoding="utf-8",
    )  # fmt: skip


def test_german_numbers_dates_excel_days_and_end_dates_are_interpreted_correctly():
    sql = (
        "select {{ parse_number(\"'1.500'\", \"'de'\") }}::text as thousand_five_hundred, "
        "{{ parse_date_de(\"'1.2.26'\") }}::text as day_first, "
        "{{ parse_date_de(\"'45658'\") }}::text as excel_day, "
        "{{ validity_to(\"'gültig bis 31.12.2025'\") }}::text as valid_to"
    )
    result = dbt("show", "--inline", sql, "--output", "json", "--log-format", "json")
    assert result.returncode == 0, result.stdout[-2000:]
    rows = None
    for line in result.stdout.splitlines():
        event = json.loads(line)
        preview = event.get("data", {}).get("preview")
        if preview:
            rows = json.loads(preview)
    assert rows == [{"thousand_five_hundred": "1500", "day_first": "2026-02-01",
                     "excel_day": "2025-01-01", "valid_to": "2026-01-01"}]  # fmt: skip


def test_ambiguous_customer_name_goes_to_review_not_auto_match():
    result = dbt("test", "--select", "customer_match_decision,test_type:unit")
    assert result.returncode == 0, result.stdout[-2000:]
    assert "PASS=1" in result.stdout


@pytest.mark.parametrize(
    ("a", "b", "edits"),
    [
        ("schilfrand vrepackungstechnik", "schilfrand verpackungstechnik", 1),  # swap
        ("elbkante industrietechnk", "elbkante industrietechnik", 1),  # missing letter
        ("elbkante industrietechnikk", "elbkante industrietechnik", 1),  # extra letter
        ("elbkante industrietechnic", "elbkante industrietechnik", 1),  # wrong letter
        ("elbkante industrietechnik", "elbkante industrietechnik", 0),
        ("kranichtal logistik", "kranichtal logistik ost", 4),
    ],
)
def test_damerau_levenshtein_counts_one_edit_per_typing_error(admin_db, a, b, edits):
    assert admin_db.execute("SELECT ref.damerau_levenshtein(%s, %s)", (a, b)).fetchone()[0] == edits


def test_letter_swaps_are_matched_by_the_typo_rule_not_by_hand(admin_db):
    method, customer = admin_db.execute(
        "SELECT match_method, customer_no FROM silver.customer_match "
        "WHERE raw_name = 'Schilfrand Vrepackungstechnik GmbH'"
    ).fetchone()
    assert (method, customer) == ("TYPO", "1004")
    assert (
        admin_db.execute(
            "SELECT count(*) FROM silver.customer_match WHERE needs_review"
        ).fetchone()[0]
        == 0
    )


# --- price history bands and re-delivered price lists ------------------------------------------


def test_groupage_history_bands_from_500_kg_are_the_price_brackets(admin_db):
    # decision 91: from 500 kg upward one band = one bracket of the standard list
    bands = admin_db.execute(
        "SELECT b.from_value, b.to_value FROM ref.history_weight_band AS b "
        "JOIN ref.history_rule AS r USING (rule_id) "
        "WHERE b.service_type = 'GROUPAGE' AND b.from_value >= 500 "
        "AND r.valid_from <= current_date AND (r.valid_to IS NULL OR current_date < r.valid_to) "
        "ORDER BY 1"
    ).fetchall()
    brackets = admin_db.execute(
        "SELECT DISTINCT l.kg_from, l.kg_to FROM ref.tariff_line AS l "
        "JOIN ref.tariff AS t USING (tariff_id) "
        "WHERE t.tariff_ref = 'STD' AND t.valid_from <= current_date AND current_date < t.valid_to "
        "AND l.kg_from >= 500 ORDER BY 1"
    ).fetchall()
    assert [(int(f), int(t)) for f, t in bands] == [(f, t) for f, t in brackets]
    assert [(int(f), int(t)) for f, t in bands][:2] == [(500, 750), (750, 1000)]


def test_every_price_list_period_of_any_file_version_is_in_silver(admin_db):
    # decision 92: a newer version replaces only the periods it contains
    def periods(sql: str) -> set:
        return set(admin_db.execute(sql).fetchall())

    received = periods(
        "SELECT DISTINCT e.logical_key, to_date(substring(x.validity_text from "
        "'(\\d{2}\\.\\d{2}\\.\\d{4})'), 'DD.MM.YYYY') "
        "FROM bronze.extracted_tariff AS x "
        "JOIN silver.extraction_versions AS e USING (extraction_id)"
    )
    in_silver = periods("SELECT DISTINCT logical_key, stated_from FROM silver.tariff")
    assert received and received == in_silver


# --- grants -------------------------------------------------------------------------------------


def test_api_user_can_read_every_ref_table(admin_db):
    missing = admin_db.execute(
        "SELECT c.relname FROM pg_class AS c JOIN pg_namespace AS n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'ref' AND c.relkind IN ('r', 'v') "
        "AND NOT has_table_privilege('api_user', c.oid, 'SELECT')"
    ).fetchall()
    assert missing == []
    published = {r[0] for r in admin_db.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'ref'"
    ).fetchall()}  # fmt: skip
    assert {"customer", "customer_contract", "tariff", "tariff_line", "surcharge_rule",
            "lane_price_history", "lane_price_history_detail"} <= published  # fmt: skip


def test_ingest_writer_cannot_change_extracted_rows(user_db):
    db = user_db("ingest_writer")
    from psycopg import errors

    with pytest.raises(errors.InsufficientPrivilege), db.transaction():
        db.execute("UPDATE bronze.extracted_tariff_line SET price_text = '0'")
    with pytest.raises(errors.InsufficientPrivilege), db.transaction():
        db.execute("DELETE FROM bronze.raw_excel_cell")
