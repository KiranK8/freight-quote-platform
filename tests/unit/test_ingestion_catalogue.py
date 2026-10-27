"""Source catalogue validation and the file readers (no database needed)."""

import copy

import pytest
import yaml

from ingestion.catalogue import SOURCES_FILE, Catalogue, Layout, load_catalogue
from ingestion.readers import SourceFormatError, read_csv, read_fixed_width

RAW = yaml.safe_load(SOURCES_FILE.read_text(encoding="utf-8"))


def catalogue_with(change) -> dict:
    data = copy.deepcopy(RAW)
    change(data["sources"])
    return data


def test_catalogue_is_valid_and_complete():
    catalogue = load_catalogue()
    assert set(catalogue.sources) >= {
        "customers_erp",
        "customers_legacy",
        "contracts",
        "tariffs",
        "rates",
        "surcharges",
        "diesel_index",
        "diesel_floater_bands",
        "toll",
        "costs",
        "shipments_old",
        "shipments_new",
        "invoices",
        "geonames",
    }
    assert catalogue.sources["shipments_old"].layout_spec is not None


@pytest.mark.parametrize(
    ("file_name", "source", "key"),
    [
        ("shipments_2025-05.csv", "shipments_new", "shipments:2025-05"),
        ("shipments_2024-11.txt", "shipments_old", "shipments:2024-11"),
        ("contract_4711_2026.docx", "contracts", "contract:4711_2026"),
        ("contract_1723_2025.pdf", "contracts", "contract:1723_2025"),
        ("customer_2238.xlsx", "tariffs", "tariff:customer_2238"),
        ("DE.zip", "geonames", "geonames:DE"),
    ],
)
def test_logical_keys(file_name, source, key):
    assert load_catalogue().sources[source].key_for(file_name) == key


def test_pattern_must_match_the_whole_name():
    tariffs = load_catalogue().sources["tariffs"]
    assert tariffs.match("customer_2238.xlsx")
    assert not tariffs.match("customer_2238.xlsx.bak")
    assert not tariffs.match("old_customer_2238.xlsx")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda s: s["tariffs"].update(pattern="(unclosed"), "invalid regular expression"),
        (
            lambda s: s["shipments_new"].update(logical_key="shipments:{month}"),
            "not named in pattern",
        ),
        (lambda s: s["tariffs"].update(target="raw_customer"), "writes to raw_excel_cell"),
        (
            lambda s: s["invoices"]["columns"].update(Netto="net_amount"),
            "not in bronze.raw_invoice",
        ),
        (lambda s: s["invoices"].update(number_locale="en"), "number_locale"),
        (lambda s: s["invoices"].pop("delimiter"), "needs a delimiter"),
    ],
)
def test_invalid_catalogue_is_rejected(change, message):
    with pytest.raises(ValueError, match=message):
        Catalogue.model_validate(catalogue_with(change))


def test_overlapping_layout_columns_are_rejected():
    with pytest.raises(ValueError, match="overlap"):
        Layout.model_validate(
            {
                "header_lines": 1,
                "columns": [
                    {"name": "A", "start": 1, "width": 5},
                    {"name": "B", "start": 4, "width": 2},
                ],
            }
        )


def test_csv_reader_keeps_values_exactly(tmp_path):
    source = load_catalogue().sources["invoices"]
    path = tmp_path / "invoices_2026-01.csv"
    path.write_bytes(
        b"Rechnungsnr;Rechnungsdatum;Kundennummer;Sendungsnr;Netto;MwSt;Brutto\r\n"
        b"RE1;31.01.2026;4711;SN1;1.500,50 ;285,10;1.785,60\r\n"
    )
    result = read_csv(path, source)
    assert result.records == [
        {
            "invoice_no": "RE1",
            "invoice_date": "31.01.2026",
            "customer_no": "4711",
            "shipment_no": "SN1",
            "net": "1.500,50 ",
            "vat": "285,10",
            "gross": "1.785,60",
        }
    ]
    assert result.payloads[0]["Netto"] == "1.500,50 "


def test_csv_reader_rejects_a_changed_header(tmp_path):
    path = tmp_path / "invoices_2026-01.csv"
    path.write_bytes(b"Rechnungsnr;Datum\r\nRE1;31.01.2026\r\n")
    with pytest.raises(SourceFormatError, match="header does not match"):
        read_csv(path, load_catalogue().sources["invoices"])


def test_fixed_width_reader_uses_the_layout(tmp_path):
    source = load_catalogue().sources["customers_legacy"]
    header = "KUNDNR  PLZ       ORT"
    line = "4711    20457     Hamburg".ljust(46) + "ELBKANTE INDUSTRIETECHNIK GMBH"
    path = tmp_path / "customers_legacy.txt"
    path.write_bytes(f"{header}\r\n{line}\r\n".encode("cp1252"))
    record = read_fixed_width(path, source).records[0]
    assert record["customer_no"] == "4711"
    assert record["plz"] == "20457"
    assert record["city"] == "Hamburg"
    assert record["name"] == "ELBKANTE INDUSTRIETECHNIK GMBH"
    assert record["status"] == ""
