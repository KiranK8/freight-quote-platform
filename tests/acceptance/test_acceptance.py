"""Acceptance tests (marker "acceptance"): the cases, the invalid set and the flows.

The runner plays everything once per test session through the EngineDriver (every case
in a transaction that is rolled back); each case, invalid request and flow is then its own
test, so a failure names the case. Also checked: bodies against the JSON Schema, no test
quotes left behind, and the approvals of the BASELINE values (warning only).
"""

import json
import re
import warnings
from pathlib import Path

import jsonschema
import pytest
import yaml

from common.db import DatabaseUnavailable, connect
from tests.acceptance import runner

pytestmark = pytest.mark.acceptance

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SPEC = yaml.safe_load((HERE / "cases.yaml").read_text(encoding="utf-8"))
SCHEMA = json.loads(
    (ROOT / "docs" / "contracts" / "quote_request.schema.json").read_text(encoding="utf-8")
)
TABLES = ("quote.rfq", "quote.quote", "quote.quote_line", "bronze.raw_rfq_request")


def _counts() -> dict:
    with connect(autocommit=True) as conn:
        return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}


@pytest.fixture(scope="module")
def run():
    try:
        before = _counts()
    except DatabaseUnavailable as exc:
        pytest.skip(str(exc).splitlines()[0])
    result = runner.run_all()
    result.rows_before, result.rows_after = before, _counts()
    return result


def _by_id(results, case_id):
    return next(r for r in results if r.case_id == case_id)


@pytest.mark.parametrize("case_id", [c["id"] for c in SPEC["cases"]])
def test_case(run, case_id):
    r = _by_id(run.cases, case_id)
    assert r.passed, "\n".join(r.problems)


@pytest.mark.parametrize("item_id", [i["id"] for i in SPEC["invalid"]])
def test_invalid_request(run, item_id):
    r = _by_id(run.invalid, item_id)
    assert r.passed, "\n".join(r.problems)


@pytest.mark.parametrize("flow", [f.removesuffix(".yaml") for f in SPEC["flows"]])
def test_flow(run, flow):
    r = _by_id(run.flows, flow)
    assert r.passed, "\n".join(r.problems)


def test_no_test_quotes_remain(run):
    assert run.rows_after == run.rows_before


def test_bodies_follow_the_json_schema():
    validator = jsonschema.Draft202012Validator(SCHEMA)
    for path in sorted((HERE / "requests").glob("*.json")):
        errors = list(validator.iter_errors(json.loads(path.read_text(encoding="utf-8"))))
        assert not errors, f"{path.name}: {errors[0].message}"
    schema_invalid = {i["file"] for i in SPEC["invalid"] if i.get("schema_valid") is False}
    for path in sorted((HERE / "invalid").glob("*.json")):
        body = json.loads(path.read_text(encoding="utf-8"))
        valid = validator.is_valid(body)
        assert valid == (path.name not in schema_invalid), path.name


def test_every_case_has_a_body_and_expected_rows():
    expected = runner.read_expected()
    for case in SPEC["cases"]:
        assert (HERE / "requests" / f"{case['id']}.json").exists()
        rows = expected.get(case["id"], [])
        assert rows and {r["source"] for r in rows} == {case["source"]}, case["id"]


def test_baseline_values_are_approved():
    """Warns (does not fail) while BASELINE values wait for the owner's approval."""
    text = (ROOT / "docs" / "acceptance" / "baseline_review.md").read_text(encoding="utf-8")
    # rows whose "approved by" or "approved at" cell (the last two) is empty
    open_items = re.findall(
        r"^\| (REQ-\d{4}) .*?(?:\|\s*\|[^|\n]*\||\|[^|\n]*\|\s*\|)\s*$", text, flags=re.M
    )
    baseline = {c["id"] for c in SPEC["cases"] if c["source"] == "BASELINE"}
    listed = set(re.findall(r"^\| (REQ-\d{4}) ", text, flags=re.M))
    assert baseline <= listed, f"BASELINE cases missing in baseline_review.md: {baseline - listed}"
    if open_items:
        warnings.warn(
            f"{len(open_items)} BASELINE values not yet approved: "
            f"{', '.join(sorted(set(open_items)))}",
            stacklevel=1,
        )


@pytest.mark.filterwarnings("ignore::DeprecationWarning")  # inside pycel
def test_hand_check_workbook_formulas_all_ok():
    """Every check cell of docs/acceptance/hand_checks.xlsx evaluates to OK (formulas
    calculated without Excel, package pycel)."""
    from openpyxl import load_workbook
    from pycel import ExcelCompiler

    path = ROOT / "docs" / "acceptance" / "hand_checks.xlsx"
    compiler = ExcelCompiler(filename=str(path))
    for ws in load_workbook(path).worksheets:
        checks = [
            compiler.evaluate(f"{ws.title}!E{r}")
            for r in range(4, ws.max_row + 1)
            if ws.cell(r, 5).value
        ]
        assert checks and set(checks) == {"OK"}, ws.title
