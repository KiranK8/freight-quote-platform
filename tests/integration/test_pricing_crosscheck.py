"""Cross-check regression (marker db): the engine re-prices every clean historical shipment
like the independent reference pricer, to the cent. The only allowed differences are the
177 shipments in crosscheck_allowlist.csv (shipment, line types, reason, decision 72-74:
rules changed on purpose in phase 7). Any other difference fails, and so does a listed
difference that disappeared (then the list must be renewed deliberately with
`python scripts/crosscheck_pricing.py --write-allowlist`). Takes about 40 s.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.db

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "crosscheck_pricing.py"


def _module():
    spec = importlib.util.spec_from_file_location("crosscheck_pricing", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["crosscheck_pricing"] = module
    spec.loader.exec_module(module)
    return module


def test_history_differs_only_in_the_allowlisted_shipments(user_db):
    cc = _module()
    allowed = cc.read_allowlist()
    assert len(allowed) == 177
    try:
        ok = cc.clean_shipments()
    except Exception as exc:  # database not reachable: skipped like the other db tests
        pytest.skip(str(exc).splitlines()[0])
    summary = cc.run(user_db("api_user"), ok)
    assert summary.shipments > 7500
    assert summary.unexplained == []
    assert cc.compare_with_allowlist(summary, allowed) == []


def test_new_or_vanished_difference_is_reported():
    cc = _module()
    summary = cc.Summary()
    summary.differences["SN1"] = {"toll": "FTL_TOLL_TABLE", "net_total": "FTL_TOLL_TABLE"}
    summary.differences["SN2"] = {"diesel": None}
    allowed = {"SN1": {"toll", "net_total"}, "SN3": {"base_net"}}
    assert cc.compare_with_allowlist(summary, allowed) == [
        "SN2: unexpected difference in diesel",
        "SN3: expected difference gone in base_net",
    ]
    assert (
        cc.compare_with_allowlist(summary, {"SN1": {"toll", "net_total"}, "SN2": {"diesel"}}) == []
    )


def test_allowlist_names_a_decision_for_every_row():
    import csv

    with (SCRIPT.parents[1] / "tests" / "integration" / "crosscheck_allowlist.csv").open(
        encoding="utf-8", newline=""
    ) as f:
        rows = list(csv.DictReader(f))
    reasons = {"MIN_AFTER_DISCOUNT": "72", "FTL_TOLL_TABLE": "73", "LIST_WITHOUT_CONTRACT": "74"}
    for r in rows:
        assert reasons[r["reason"]] == r["decision"], r
        assert r["line_types"]
    assert len({r["shipment_no"] for r in rows}) == len(rows)
