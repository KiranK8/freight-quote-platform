"""Layout extractors on small hand-made samples (no database needed)."""

from openpyxl.utils import get_column_letter

from ingestion.extractors import contract, cost, rates, surcharge, tariff, toll
from ingestion.extractors.base import Block, Cell, Sheet


def sheet(name: str, values: dict[tuple[int, int], object]) -> Sheet:
    cells = []
    for (r, c), v in values.items():
        vtype = "n" if isinstance(v, int | float) else "s"
        cells.append(Cell(name, f"{get_column_letter(c)}{r}", r, c, str(v), vtype))
    return Sheet(name, cells)


def grid(
    header_row: int,
    zones: list[str],
    brackets: list[str],
    price=lambda b, z: 10.0 + b + z,
    unit: list[str] | None = None,
    bracket_col: int = 1,
) -> dict:
    values: dict[tuple[int, int], object] = {}
    first_zone_col = bracket_col + (2 if unit else 1)
    if unit:
        values[(header_row, bracket_col + 1)] = "Einheit"
    for zi, z in enumerate(zones):
        values[(header_row, first_zone_col + zi)] = z
    for bi, b in enumerate(brackets):
        values[(header_row + 1 + bi, bracket_col)] = b
        if unit:
            values[(header_row + 1 + bi, bracket_col + 1)] = unit[bi]
        for zi in range(len(zones)):
            p = price(bi, zi)
            if p is not None:
                values[(header_row + 1 + bi, first_zone_col + zi)] = p
    return values


ZONES = ["Zone 1", "Zone 2", "Zone 3"]


def test_tariff_zones_in_columns_with_unit_column_validity_and_minimum():
    values = {(4, 1): "Haustarif Stückgut 2026", (5, 1): "gültig vom 01.01.2026 bis 31.12.2026"}
    values |= grid(8, ZONES, ["1-30", "2001-2500"], unit=["EUR/Sendung", "EUR/100 kg"])
    values[(12, 1)] = "3) Mindestfracht je Sendung: 45,00 EUR."
    out = tariff.extract({"Tarif 2026": sheet("Tarif 2026", values)})
    (head,) = out["extracted_tariff"]
    assert head.values["orientation"] == "ZONES_IN_COLUMNS"
    assert head.values["validity_text"] == "gültig vom 01.01.2026 bis 31.12.2026"
    assert head.values["minimum_text"] == "45,00"
    assert head.values["document_title_text"] == "Haustarif Stückgut 2026"
    lines = out["extracted_tariff_line"]
    assert len(lines) == 6
    z3 = next(
        x
        for x in lines
        if x.values["zone_text"] == "Zone 3" and x.values["bracket_text"] == "2001-2500"
    )
    assert z3.values["price_text"] == "13.0"
    assert z3.values["unit_text"] == "EUR/100 kg"
    assert z3.refs == {"price": "E10", "zone": "E8", "bracket": "A10", "unit": "B10"}


def test_tariff_zones_in_rows():
    values = {(5, 1): "gültig vom 01.01.2026 bis 31.12.2026", (8, 1): "Zone"}
    for bi, b in enumerate(["1-30 kg", "31-50 kg", "51-100 kg"]):
        values[(8, 2 + bi)] = b
    for z in range(1, 4):
        values[(8 + z, 1)] = z
        for bi in range(3):
            values[(8 + z, 2 + bi)] = 40.0 + z + bi
    out = tariff.extract({"KT": sheet("KT", values)})
    assert out["extracted_tariff"][0].values["orientation"] == "ZONES_IN_ROWS"
    assert len(out["extracted_tariff_line"]) == 9
    line = next(
        x
        for x in out["extracted_tariff_line"]
        if x.values["zone_text"] == "2" and x.values["bracket_text"] == "51-100 kg"
    )
    assert line.values["price_text"] == "44.0"


def test_tariff_two_tables_on_one_sheet_each_with_its_own_validity():
    values = {
        (5, 1): "gültig vom 01.11.2024 bis 31.12.2026",
        (8, 1): "Tabelle A – gültig vom 01.11.2024 bis 31.12.2025",
        (20, 1): "Tabelle B – gültig ab 01.12.2025",
    }
    values |= grid(9, ZONES, ["1-30", "31-50"])
    values |= grid(21, ZONES, ["1-30", "31-50"])
    out = tariff.extract({"KT": sheet("KT", values)})
    heads = out["extracted_tariff"]
    assert [h.values["validity_text"] for h in heads] == [
        "Tabelle A – gültig vom 01.11.2024 bis 31.12.2025",
        "Tabelle B – gültig ab 01.12.2025",
    ]
    assert [h.values["sheet_validity_text"] for h in heads] == [
        "gültig vom 01.11.2024 bis 31.12.2026"
    ] * 2
    assert {x.values["table_no"] for x in out["extracted_tariff_line"]} == {1, 2}


def test_tariff_text_prices_on_request_empty_column_and_special_labels():
    values = {(5, 1): "gültig vom 01.01.2026 bis 31.12.2026"}
    prices = {
        (0, 0): "45,00",
        (0, 1): "50,40",
        (0, 2): "auf Anfrage",
        (1, 0): "15,02",
        (1, 1): "16,82",
        (1, 2): "18,10",
    }
    values |= grid(
        8,
        ["Z1", "Z2", "Z3"],
        ["bis 30 kg pauschal je Sendung", "2.001-2.500 kg"],
        price=lambda b, z: prices[(b, z)],
    )
    # an empty column B between labels and prices is simply skipped
    shifted = {(r, c + 1 if c > 1 else c): v for (r, c), v in values.items()}
    out = tariff.extract({"KT": sheet("KT", shifted)})
    lines = {
        (x.values["zone_text"], x.values["bracket_text"]): x for x in out["extracted_tariff_line"]
    }
    assert lines[("Z3", "bis 30 kg pauschal je Sendung")].values["price_text"] == "auf Anfrage"
    assert lines[("Z1", "2.001-2.500 kg")].values["price_text"] == "15,02"
    assert lines[("Z1", "2.001-2.500 kg")].values["price_value_type"] == "s"


def test_tariff_footnotes_are_not_brackets():
    values = {(5, 1): "gültig vom 01.01.2026 bis 31.12.2026"}
    values |= grid(8, ZONES, ["1-30", "31-50"])
    values[(11, 1)] = "1) Sendungen bis 100 kg: Preis je Sendung (Spalte Einheit)."
    out = tariff.extract({"T": sheet("T", values)})
    assert len(out["extracted_tariff_line"]) == 6
    assert "Sendungen bis 100 kg" in out["extracted_tariff"][0].values["footnote_text"]


def test_rates_ftl_and_part_load():
    ftl = sheet(
        "FTL 2026",
        {
            (
                2,
                1,
            ): "Komplettladungen (FTL) – Preise in EUR je km, gültig vom 01.01.2026 bis 31.12.2026",
            (4, 1): "Fahrzeug",
            (4, 2): "0-100 km",
            (4, 3): "101-250 km",
            (4, 4): "Mindestpreis EUR",
            (5, 1): "40t",
            (5, 2): 2.6,
            (5, 3): 2.05,
            (5, 4): 450.0,
        },
    )
    part = sheet(
        "Teilladung 2026",
        {
            (
                2,
                1,
            ): "Teilladungen – Preise in EUR je Lademeter, gültig vom 01.01.2026 bis 31.12.2026",
            (4, 1): "Entfernung",
            (4, 2): "EUR je Lademeter",
            (5, 1): "0-100 km",
            (5, 2): 35.0,
        },
    )
    out = rates.extract({"FTL 2026": ftl, "Teilladung 2026": part})
    assert [
        (x.values["km_band_text"], x.values["price_text"], x.values["min_price_text"])
        for x in out["extracted_ftl_rate"]
    ] == [("0-100 km", "2.6", "450.0"), ("101-250 km", "2.05", "450.0")]
    assert out["extracted_part_load_rate"][0].values["price_text"] == "35.0"


def test_surcharge_columns_found_by_header_text():
    s = sheet(
        "Zuschläge 2026",
        {
            (2, 1): "Zuschlagsliste 2026, gültig vom 01.01.2026 bis 31.12.2026",
            (4, 1): "Zuschlag",
            (4, 2): "Betrag",
            (4, 3): "Einheit",
            (4, 4): "Berechnungsgrundlage",
            (4, 5): "Bedingungen",
            (4, 6): "Mindestbetrag EUR",
            (5, 1): "Warenversicherung",
            (5, 2): 0.1,
            (5, 3): "% Warenwert",
            (5, 6): 10.0,
            (6, 1): "Avisierung",
            (6, 2): 15.0,
            (6, 3): "EUR/Sendung",
        },
    )
    rows = surcharge.extract({"Zuschläge 2026": s})["extracted_surcharge"]
    assert [r.values["name_text"] for r in rows] == ["Warenversicherung", "Avisierung"]
    assert rows[0].values["minimum_text"] == "10.0"
    assert rows[1].values["minimum_text"] is None
    assert rows[1].refs["value"] == "B6"


def test_cost_grid_subcontractor_ftl_and_extras():
    grid_sheet = {
        (1, 1): "Isarbogen Linienverkehr GmbH – Stückgut-Einkaufspreise, "
        "gültig vom 01.01.2026 bis 31.12.2026"
    }
    grid_sheet |= grid(3, ZONES, ["2001-2500"], unit=["EUR/100 kg"])
    sheets = {
        "Subunternehmer": sheet(
            "Subunternehmer",
            {
                (3, 1): "ID",
                (3, 2): "Name",
                (3, 3): "PLZ-Bereiche (erste Ziffer)",
                (4, 1): "SUB1",
                (4, 2): "Isarbogen",
                (4, 3): "7xxxx, 8xxxx",
            },
        ),
        "SUB1 Stückgut 2026": sheet("SUB1 Stückgut 2026", grid_sheet),
        "FTL Kosten": sheet(
            "FTL Kosten",
            {
                (3, 1): "gültig ab",
                (3, 2): "gültig bis",
                (3, 3): "Fahrzeug",
                (3, 4): "Entfernung",
                (3, 5): "EUR je km",
                (4, 1): "01.01.2026",
                (4, 2): "31.12.2026",
                (4, 3): "40t",
                (4, 4): "0-100 km",
                (4, 5): 1.95,
            },
        ),
        "Nebenkosten": sheet(
            "Nebenkosten",
            {
                (3, 1): "Jahr",
                (3, 2): "Leistung",
                (3, 3): "Betrag",
                (3, 4): "Einheit",
                (4, 1): 2026,
                (4, 2): "Avisierung",
                (4, 3): 5.0,
                (4, 4): "EUR/Sendung",
            },
        ),
    }
    out = cost.extract(sheets)
    assert out["extracted_subcontractor"][0].values["areas_text"] == "7xxxx, 8xxxx"
    assert {r.values["sub_id_text"] for r in out["extracted_cost_rate"]} == {"SUB1"}
    assert len(out["extracted_cost_rate"]) == 3
    assert out["extracted_ftl_cost"][0].values["valid_to_text"] == "31.12.2026"
    assert out["extracted_cost_extra"][0].values["year_text"] == "2026"


def block(no, text, kind="PARAGRAPH", table=None) -> Block:
    t = table or (None, None, None)
    return Block(1, no, kind, text, *t)


def test_toll_table():
    blocks = [
        block(1, "Mautsätze 2026 für Lkw", "LINE"),
        block(2, "Gültig ab 01.01.2026. Mautsatz in Cent je Kilometer", "LINE"),
    ]
    cells = [
        ["Gewichtsklasse", "Achsen", "Schadstoffklasse", "CO2-Klasse 1", "CO2-Klasse 2"],
        ["über 18 t", "5 und mehr", "Euro VI", "34,8", "32,7"],
    ]
    for r, row in enumerate(cells, start=1):
        for c, text in enumerate(row, start=1):
            blocks.append(block(3, text, "TABLE_CELL", (1, r, c)))
    rows = toll.extract(blocks)["extracted_toll_rate"]
    assert [(r.values["co2_class_text"], r.values["ct_per_km_text"]) for r in rows] == [
        ("CO2-Klasse 1", "34,8"),
        ("CO2-Klasse 2", "32,7"),
    ]
    assert rows[0].values["validity_text"].startswith("Gültig ab 01.01.2026")


CONTRACT_4711 = [
    "Rahmenvertrag über nationale Stückgut- und Ladungsverkehre",
    "Vertragsnummer: RV-2026-4711",
    "und",
    "Elbkante Industrietechnik GmbH, Buchenweg 148, 20457 Hamburg, Kundennummer 4711 "
    "– nachfolgend Auftraggeber –",
    "Der Vertrag gilt vom 01.01.2026 bis 31.12.2026.",
    "Grundlage der Frachtberechnung ist der Haustarif 2026 des Auftragnehmers.",
    "Auf die Grundfracht werden 8 v.H. Rabatt gewährt.",
    "Der Dieselzuschlag richtet sich nach dem Dieselfloater des Auftragnehmers.",
    "Die Maut wird mit 9,5 % der Nettofracht berechnet.",
    "Rechnungen sind innerhalb von 30 Tagen ohne Abzug zahlbar.",
]


def terms(blocks: list[Block]) -> dict[str, list]:
    found: dict[str, list] = {}
    for r in contract.extract(blocks)["extracted_contract_term"]:
        found.setdefault(r.values["term"], []).append(r)
    return found


def test_contract_terms_of_the_example_customer():
    found = terms([block(i, t) for i, t in enumerate(CONTRACT_4711, start=1)])
    assert set(found) == {
        "CONTRACT_ID",
        "CUSTOMER",
        "VALIDITY",
        "PRICE_BASIS",
        "DISCOUNT",
        "DIESEL",
        "TOLL",
        "PAYMENT_TERMS",
    }
    assert all(len(v) == 1 for v in found.values())
    customer = found["CUSTOMER"][0].values
    assert (customer["value_text"], customer["value2_text"]) == (
        "4711",
        "Elbkante Industrietechnik GmbH",
    )
    discount = found["DISCOUNT"][0]
    assert discount.values["value_text"] == "8"
    assert discount.values["evidence_text"] == "Auf die Grundfracht werden 8 v.H. Rabatt gewährt."
    assert discount.values["pattern_id"] == "DISCOUNT_VH"
    assert discount.source_ref == "block 7"
    assert found["VALIDITY"][0].values["value2_text"] == "31.12.2026"
    assert found["TOLL"][0].values["detail_text"] == "PERCENT"
    assert found["DIESEL"][0].values["detail_text"] == "FLOATER"


def test_contract_wording_variants():
    texts = {
        "Der Auftraggeber erhält einen Nachlass von 5,5 Prozent auf die Grundfracht.": (
            "DISCOUNT",
            "5,5",
        ),
        "Auf die Tarifpreise wird kein Rabatt gewährt.": ("DISCOUNT", "kein"),
        "Laufzeit: 01.01.2025 – 31.12.2026.": ("VALIDITY", "01.01.2025"),
        "Der Vertrag tritt am 1. Januar 2026 in Kraft und endet am 31. Dezember 2026.": (
            "VALIDITY",
            "1. Januar 2026",
        ),
        "Es gilt ein pauschaler Dieselzuschlag von 9,5 % auf die Nettofracht.": ("DIESEL", "9,5"),
        "Die Maut wird mit 0,048 EUR je Lastkilometer berechnet.": ("TOLL", "0,048"),
        "Die Maut ist in den vereinbarten Frachtpreisen enthalten.": ("TOLL", "enthalten"),
        "Grundlage ist der Kundentarif KT-6373 in der jeweils gültigen Fassung.": (
            "PRICE_BASIS",
            "Kundentarif KT-6373",
        ),
    }
    for text, (term, value) in texts.items():
        found = terms([block(1, text)])
        assert found[term][0].values["value_text"] == value, text


def test_contract_year_only_and_table_discount_have_low_confidence():
    found = terms([block(1, "Dieser Vertrag gilt für das Jahr 2026.")])
    assert found["VALIDITY"][0].confidence < 0.9
    assert found["VALIDITY"][0].values["detail_text"] == "YEAR_ONLY"
    table = [
        block(2, t, "TABLE_CELL", (1, r, c))
        for (r, c), t in {
            (1, 1): "Leistung",
            (1, 2): "Rabatt",
            (2, 1): "Stückgut national",
            (2, 2): "7 %",
        }.items()
    ]
    found = terms(table)
    assert found["DISCOUNT"][0].values["value_text"] == "7"
    assert found["DISCOUNT"][0].confidence < 0.9


def test_pdf_lines_are_joined_for_matching():
    lines = [
        "Elbkante Industrietechnik GmbH, Buchenweg 148, 20457 Hamburg, Kundennummer 4711",
        "– nachfolgend Auftraggeber –",
        "Der Vertrag gilt vom 01.01.2026 bis",
        "31.12.2026.",
    ]
    found = terms([block(i, t, "LINE") for i, t in enumerate(lines, start=1)])
    validity = found["VALIDITY"][0]
    assert validity.values["value2_text"] == "31.12.2026"
    assert validity.values["evidence_text"] == "Der Vertrag gilt vom 01.01.2026 bis 31.12.2026."
