"""Synthetic data: reproducibility, file counts, file formats, names and addresses."""

import io
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

from data_generator.common import load_forbidden_patterns, sha256_hex
from data_generator.manifest import load_manifest

pytestmark = pytest.mark.db

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_in_memory_build_matches_the_manifest(files):
    expected = load_manifest()["files"]
    assert sorted(files) == sorted(expected)
    different = [p for p, d in files.items() if sha256_hex(d) != expected[p]["sha256"]]
    assert different == []


def test_a_fresh_run_in_another_process_is_byte_identical(tmp_path):
    """Generate into a temporary folder with a different hash seed: same bytes."""
    code = (
        "import sys; from pathlib import Path; from data_generator.cli import generate; "
        "generate(None, Path(sys.argv[1]))"
    )
    env = {**os.environ, "PYTHONHASHSEED": "12345"}
    subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)], cwd=PROJECT_ROOT, env=env, check=True
    )
    expected = load_manifest()["files"]
    produced = {
        p.relative_to(tmp_path).as_posix(): p.read_bytes()
        for p in tmp_path.rglob("*")
        if p.is_file()
    }
    assert sorted(produced) == sorted(expected)
    for path, data in produced.items():
        assert sha256_hex(data) == expected[path]["sha256"], path
        assert len(data) == expected[path]["bytes"], path


def test_manifest_records_seed_and_reference_date():
    manifest = load_manifest()
    assert manifest["seed"] == 20261031
    assert manifest["reference_date"] == "2026-10-31"
    assert manifest["file_count"] == len(manifest["files"])


def test_file_counts(raw):
    folders = Counter(p.split("/")[0] for p in raw)
    # 91 files of phase 5 + 30 renewed 2027 contracts + the 2027 toll table (phase 8)
    assert len(raw) == 122
    assert folders == {
        "customers": 2,
        "contracts": 70,
        "tariffs": 7,
        "rates": 1,
        "surcharges": 1,
        "diesel": 2,
        "toll": 2,
        "costs": 1,
        "shipments": 24,
        "invoices": 12,
    }
    contracts = [p for p in raw if p.startswith("contracts/")]
    assert Counter(p.rsplit(".", 1)[1] for p in contracts) == {"docx": 66, "pdf": 4}
    shipments = [p for p in raw if p.startswith("shipments/")]
    assert Counter(p.rsplit(".", 1)[1] for p in shipments) == {"txt": 6, "csv": 18}


def test_record_counts(world, gt):
    assert len(world.customers) == len(gt["customers.csv"]) == 40
    assert len(world.contracts) == len(gt["contracts.csv"]) == 70  # 40 + 30 renewals 2027
    assert sum(c.in_erp for c in world.customers) == 36
    assert sum(c.in_legacy for c in world.customers) == 30
    assert sum(c.in_legacy and not c.in_erp for c in world.customers) == 4
    assert len({c.customer_no for c in world.contracts}) == 34
    assert 8000 * 0.95 <= len(gt["shipments_clean.csv"]) <= 8000 * 1.05
    months = Counter(s.ship_date.strftime("%Y-%m") for s in world.shipments)
    assert len(months) == 24


def test_office_files_open(raw):
    for path, data in raw.items():
        if path.endswith(".xlsx"):
            wb = load_workbook(io.BytesIO(data))
            assert wb.sheetnames, path
        elif path.endswith(".docx"):
            assert any(p.text.strip() for p in Document(io.BytesIO(data)).paragraphs), path
        elif path.endswith(".pdf"):
            text = PdfReader(io.BytesIO(data)).pages[0].extract_text()
            assert len(text) > 100, path


def test_text_files_have_the_expected_encoding_and_layout(raw, files):
    for path, data in raw.items():
        if path.endswith(".csv"):
            assert not data.startswith(b"\xef\xbb\xbf"), path  # no byte order mark
            header = data.decode("utf-8").split("\r\n")[0]
            assert ";" in header and "," not in header, path
            assert b"\r\n" in data, path
        elif path.endswith(".txt"):
            data.decode("cp1252")  # old system files: Windows code page 1252
            assert b"\r\n" in data, path
    for path, data in files.items():
        if path.startswith("data/ground_truth/"):
            text = data.decode("utf-8")
            assert "\r" not in text and "," in text.split("\n")[0], path


def test_contract_and_price_list_metadata_uses_the_company_name(world, raw):
    company = world.ref.company["name"]
    for path, data in raw.items():
        if path.endswith(".xlsx"):
            assert load_workbook(io.BytesIO(data)).properties.creator == company, path
        elif path.endswith(".docx"):
            assert Document(io.BytesIO(data)).core_properties.author == company, path
        elif path.endswith(".pdf"):
            assert PdfReader(io.BytesIO(data)).metadata.author == company, path


def _texts(raw: dict[str, bytes]):
    for path, data in raw.items():
        if path.endswith(".csv"):
            yield path, data.decode("utf-8")
        elif path.endswith(".txt"):
            yield path, data.decode("cp1252")
        elif path.endswith(".xlsx"):
            wb = load_workbook(io.BytesIO(data), read_only=True)
            cells = [
                str(v)
                for ws in wb.worksheets
                for row in ws.iter_rows(values_only=True)
                for v in row
                if v is not None
            ]
            yield path, "\n".join(cells)
        elif path.endswith(".docx"):
            doc = Document(io.BytesIO(data))
            yield path, "\n".join(p.text for p in doc.paragraphs)
        elif path.endswith(".pdf"):
            yield path, "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)


def test_no_forbidden_words_in_generated_files(files, raw):
    patterns = load_forbidden_patterns()
    if not patterns:
        pytest.skip("Git hook word list not found")
    texts = dict(_texts(raw))
    texts.update({p: d.decode("utf-8") for p, d in files.items() if p.startswith("data/ground")})
    hits = [(path, p.pattern) for path, text in texts.items() for p in patterns if p.search(text)]
    assert hits == []


def test_names_are_not_organisations_from_the_postcode_data(world):
    names = [c.name for c in world.customers] + [a for c in world.customers for a in c.aliases]
    names += [c.street for c in world.customers] + [c.contact for c in world.customers]
    names += [s.name for s in world.book.subcontractors]
    problems = [(n, world.guard.problem(n)) for n in names if world.guard.problem(n)]
    assert problems == []


def test_only_invented_contact_data(world):
    for c in world.customers:
        assert c.email.endswith(".example"), c.email
        assert re.match(r"\+49 30 0000\d{4}\Z", c.phone), c.phone
    assert len({c.phone for c in world.customers}) == 40


def test_all_postcodes_are_exact_and_need_no_review(world):
    exact = world.ref.postcodes  # EXACT and review_required false only
    assert all(c.plz in exact for c in world.customers)
    assert all(s.from_plz in exact and s.to_plz in exact for s in world.shipments)


def test_output_paths_stay_in_the_two_generator_folders(files):
    assert all(p.startswith(("data/raw/synthetic/", "data/ground_truth/")) for p in files), (
        "generator must never write elsewhere (for example data/raw/geonames)"
    )


def test_yearly_update_2027(world, gt):
    """Phase 8: 2027 versions derived from 2026 as configured (year_2027)."""
    y27 = date(2027, 1, 1)
    renewals = [c for c in world.contracts if c.valid_from == y27]
    ending = {c.customer_no for c in world.contracts if c.valid_to == y27}
    assert len(renewals) == 30 and len(ending - {c.customer_no for c in renewals}) == 4
    assert all(c.valid_to == date(2028, 1, 1) and c.file.endswith("_2027.docx") for c in renewals)
    example = [c for c in renewals if c.customer_no == "4711"][0]
    assert example.discount_pct == 8
    std = {t.tariff_id: t for t in world.tariffs if t.owner == "STANDARD"}
    anchor = {
        k: next(ln.price for ln in t.lines if (ln.zone, ln.kg_from) == (7, 2000))
        for k, t in std.items()
    }
    assert (anchor["STD-2026"], anchor["STD-2027"]) == (Decimal("15.80"), Decimal("16.27"))
    for t in world.tariffs:
        if t.tariff_id.endswith("-2027") and t.owner != "STANDARD":
            before = [x for x in world.tariffs if x.owner_ref == t.owner_ref and x.valid_to == y27][
                0
            ]
            ratios = {
                ln.price / b.price for ln, b in zip(t.lines, before.lines, strict=True) if b.price
            }
            assert all(Decimal("1.015") < r < Decimal("1.045") for r in ratios), t.tariff_id
            assert all(ln.price is not None for ln in t.lines)
    avis = {r.valid_from: r.value for r in world.book.surcharges if r.code == "AVIS"}
    assert avis[y27] == Decimal("16.00") and avis[date(2026, 1, 1)] == Decimal("15.00")
    cost = {
        (c.valid_from, c.sub_id): c.cost
        for c in world.book.cost_lines
        if (c.zone, c.kg_from) == (7, 2000)
    }
    assert cost[(y27, "SUB1")] == Decimal("12.20")  # 11.90 x 1.025
    tolls = {r["valid_from"] for r in world.toll_rows}
    assert tolls == {"2026-01-01", "2027-01-01"}
    assert len(gt["toll_rates.csv"]) == 50
