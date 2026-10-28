"""Quote documents: access rules, storage and totals (phase 11, decision 120).

In-process (any computer): Excel downloads, access rules, events, regeneration for a new
version, and "total on the page = total in Excel" with the formulas evaluated (pycel).
PDFs need WeasyPrint, which runs only in the API container: tests/api/test_live.py
compares page = PDF = Excel over HTTPS against the container.
"""

from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from openpyxl import load_workbook
from pycel import ExcelCompiler

from tests.api.conftest import ADMIN, ANALYST, CUSTOMER_2250, CUSTOMER_4711, GUEST, body, submit
from tests.api.tokens import bearer

pytestmark = [
    pytest.mark.api,
    pytest.mark.db,
    pytest.mark.filterwarnings("ignore::DeprecationWarning"),  # inside pycel
]
ROOT = Path(__file__).resolve().parents[2]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# worked example, three options (percent lines), part load, full truck (guest)
CASES = ("REQ-0001", "REQ-0002", "REQ-0011", "REQ-0013")


def headers_for(case: str) -> dict[str, str]:
    spec = yaml.safe_load((ROOT / "tests" / "acceptance" / "cases.yaml").read_text("utf-8"))
    found = next(c for c in spec["cases"] if c["id"] == case)
    auth = found.get("auth") or {}
    if auth.get("kind") == "GUEST":
        return GUEST
    return bearer(f"dev-customer-{auth.get('customer_id', '4711')}")


def excel_total(content: bytes, tmp_path: Path) -> tuple[Decimal, dict]:
    path = tmp_path / "quote.xlsx"
    path.write_bytes(content)
    meta_sheet = load_workbook(io.BytesIO(content))["_meta"]
    meta = {r[0].value: r[1].value for r in meta_sheet.iter_rows()}
    value = ExcelCompiler(filename=str(path)).evaluate(meta["total_cell"])
    return Decimal(str(value)).quantize(Decimal("0.01")), meta


def download(client, option: dict, kind: str, headers: dict, lang: str = "de"):
    if option.get("guest_link"):
        token = option["guest_link"].rsplit("/", 1)[1]
        quote = option["quote_number"]
        return client.get(f"/api/v1/guest/requests/{token}/quotes/{quote}/{kind}?lang={lang}")
    return client.get(
        f"/api/v1/quotes/{option['quote_number']}/{kind}?lang={lang}", headers=headers
    )


@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize("case", CASES)
def test_excel_total_equals_the_page(client, tmp_path, case, lang):
    headers = headers_for(case)
    answer = submit(client, body(case), headers)
    for option in answer["options"]:
        if option.get("gross_eur") is None:
            continue
        r = download(client, option, "xlsx", headers, lang)
        assert r.status_code == 200, r.text
        assert r.headers["content-type"] == XLSX
        assert r.headers["content-disposition"].endswith(f'-v1-{lang}.xlsx"')
        total, meta = excel_total(r.content, tmp_path)
        assert total == Decimal(option["gross_eur"]), (case, option["service_level"])
        assert (meta["quote_no"], meta["version"], meta["language"]) == (
            option["quote_number"],
            1,
            lang,
        )


def test_download_rules_owner_other_customer_pending_and_events(client):
    quote = submit(client, body(), CUSTOMER_4711)["options"][0]["quote_number"]
    first = client.get(f"/api/v1/quotes/{quote}/xlsx", headers=CUSTOMER_4711)
    assert first.status_code == 200
    again = client.get(f"/api/v1/quotes/{quote}/xlsx", headers=CUSTOMER_4711)
    assert again.content == first.content  # served from the stored file, not made again
    other = client.get(f"/api/v1/quotes/{quote}/xlsx", headers=CUSTOMER_2250)
    assert other.status_code == 404 and other.json()["errors"][0]["code"] == "NOT_FOUND"
    assert client.get(f"/api/v1/quotes/{quote}/xlsx").status_code == 401
    assert client.get(f"/api/v1/quotes/{quote}/xlsx", headers=ANALYST).status_code == 403
    assert client.get(f"/api/v1/quotes/{quote}/doc", headers=CUSTOMER_4711).status_code == 422
    events = client.get(f"/api/v1/analyst/quotes/{quote}", headers=ANALYST).json()["events"]
    downloads = [e for e in events if e["event"] == "XLSX_DOWNLOADED"]
    assert [e["detail"]["generated"] for e in downloads] == [True, False]

    # a quote waiting for approval has no document yet (REQ-0004: case 4, margin too low)
    pending = submit(client, body("REQ-0004"), bearer("dev-customer-2250"))["options"][0]
    assert pending["status"] == "PENDING_APPROVAL"
    r = client.get(
        f"/api/v1/quotes/{pending['quote_number']}/pdf", headers=bearer("dev-customer-2250")
    )
    assert r.status_code == 409 and r.json()["errors"][0]["code"] == "DOCUMENT_NOT_AVAILABLE"


def test_guest_downloads_with_the_link_only(client):
    option = submit(client, body("REQ-0003"), GUEST)["options"][0]
    token = option["guest_link"].rsplit("/", 1)[1]
    quote = option["quote_number"]
    assert client.get(f"/api/v1/guest/requests/{token}/quotes/{quote}/xlsx").status_code == 200
    wrong = token[:8] + ("A" if token[8] != "A" else "B") + token[9:]
    assert client.get(f"/api/v1/guest/requests/{wrong}/quotes/{quote}/xlsx").status_code == 404
    # another request's quote number through this link: 404
    other = submit(client, body(), CUSTOMER_4711)["options"][0]["quote_number"]
    assert client.get(f"/api/v1/guest/requests/{token}/quotes/{other}/xlsx").status_code == 404


def test_new_version_gets_new_documents(admin_client, tmp_path):
    client = admin_client
    option = submit(client, body(), CUSTOMER_4711)["options"][0]
    quote = option["quote_number"]
    v1 = client.get(f"/api/v1/quotes/{quote}/xlsx", headers=CUSTOMER_4711)
    assert excel_total(v1.content, tmp_path)[0] == Decimal("592.76")
    with client.app.state.db_source() as c:
        c.execute("UPDATE ref.surcharge_rule SET value = value + 10 WHERE charge_code = 'AVIS'")
        c.execute("UPDATE ref.build_info SET build_id = 'test-reference-change'")
    assert (
        client.post(f"/api/v1/analyst/quotes/{quote}/reprice", headers=ANALYST).status_code == 200
    )
    v2 = client.get(f"/api/v1/quotes/{quote}/xlsx", headers=CUSTOMER_4711)
    assert v2.headers["content-disposition"].endswith('-v2-de.xlsx"')
    total, meta = excel_total(v2.content, tmp_path)
    assert (total, meta["version"]) == (Decimal("604.66"), 2)
    with client.app.state.db_source() as c:
        rows = c.execute(
            "SELECT version, sha256 FROM quote.quote_document WHERE quote_id = %s ORDER BY 1",
            (quote,),
        ).fetchall()
    assert [r[0] for r in rows] == [1, 2] and rows[0][1] != rows[1][1]
    assert client.get("/api/v1/admin/status", headers=ADMIN).status_code == 200
