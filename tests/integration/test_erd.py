"""Integration tests for the database diagram (scripts/generate_erd.py).

Needs the running database (marker db): every join, key and preset in
docs/erd/joins.yaml must match the live catalog, so a renamed or dropped column
breaks this test instead of silently breaking the diagram.
Run: pytest -m db -v tests/integration/test_erd.py
"""

import copy
import importlib.util
import json
import re

import pytest
import yaml

from common.config import PROJECT_ROOT

pytestmark = pytest.mark.db

# scripts/ is not a package: load the builder module from its file.
_spec = importlib.util.spec_from_file_location(
    "generate_erd", PROJECT_ROOT / "scripts" / "generate_erd.py"
)
erd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(erd)


@pytest.fixture
def spec() -> dict:
    with erd.JOINS_FILE.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def build(admin_db, spec: dict) -> dict:
    return erd.build(erd.read_catalog(admin_db), erd.read_manifest(erd.MANIFEST_FILE), spec)


def test_every_documented_join_matches_the_database(admin_db, spec):
    data = build(admin_db, spec)
    ids = {t["id"] for t in data["tables"]}
    assert "quote.quote" in ids and "ref.customer" in ids
    documented = [link for link in data["links"] if link["kind"] in ("logical", "range")]
    assert len(documented) >= len(spec["joins"])
    for link in data["links"]:
        assert link["from"] in ids and link["to"] in ids


def test_every_foreign_key_is_drawn(admin_db, spec):
    fk_count = admin_db.execute(
        """SELECT count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace
           WHERE c.contype = 'f' AND n.nspname = ANY(%s)""",
        (list(erd.SCHEMAS),),
    ).fetchone()[0]
    data = build(admin_db, spec)
    assert sum(1 for link in data["links"] if link["kind"] == "fk") == fk_count


def test_unknown_column_is_refused(admin_db, spec):
    broken = copy.deepcopy(spec)
    broken["joins"].append({"from": "quote.rfq.no_such_column", "to": "ref.customer.customer_no"})
    with pytest.raises(erd.ErdError, match="no_such_column"):
        build(admin_db, broken)


def test_single_schema_view_keeps_only_its_tables(admin_db, spec):
    full = build(admin_db, spec)
    ref = erd.scope_to_schema(copy.deepcopy(full), "ref", spec)
    ids = {t["id"] for t in ref["tables"]}
    assert ids == {t["id"] for t in full["tables"] if t["schema"] == "ref"}
    assert all(x["from"] in ids and x["to"] in ids for x in ref["links"])
    # every lane is one subject group, and every table sits in exactly one lane
    assert sum(lane["count"] for lane in ref["lanes"]) == len(ids)
    # joins leaving ref are not lost: the referenced customer lists quote.rfq
    customer = next(t for t in ref["tables"] if t["id"] == "ref.customer")
    assert any(x["other"] == "quote.rfq" and not x["out"] for x in customer["external"])


def test_rendered_page_contains_the_data(admin_db, spec):
    html = erd.render(build(admin_db, spec))
    assert erd.DATA_PLACEHOLDER not in html
    payload = re.search(r'<script id="erd-data" type="application/json">(.*?)</script>', html, re.S)
    assert payload, "data element missing"
    assert json.loads(payload.group(1))["meta"]["tables"] > 100
