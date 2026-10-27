"""Price list extractor: every price table of every sheet of a tariff workbook.

Handles the layouts found in the price lists: zones as column headers ("Zone 7", "Z7")
or as row labels (a "Zone" column with 1-8), bracket labels as plain ranges, with
thousands dots or as "bis 30 kg pauschal je Sendung", an optional "Einheit" column,
merged title cells, empty columns, two tables on one sheet, text prices ("15,02") and
"auf Anfrage". The validity is the nearest "gültig" text above the table; footnotes
(numbered "1) ...") and the minimum charge are taken from the sheet.
"""

from __future__ import annotations

import re

from ingestion.extractors.base import (
    VALIDITY_RE,
    Located,
    Sheet,
    grid_tables,
)

NAME = "tariff"
VERSION = "1"
TABLES = ("extracted_tariff", "extracted_tariff_line")

FOOTNOTE_RE = re.compile(r"^\s*\d\)\s")
MINIMUM_RE = re.compile(r"Mindestfracht[^0-9]*(\d{1,3}(?:\.\d{3})*,\d{2})")
PRICE_LIKE_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)*|auf Anfrage)\s*$", re.I)


def _document_title(sheet: Sheet, header_row: int) -> tuple[str | None, str | None]:
    """The title line: the first text above the table that names a tariff."""
    for c in sheet.find(re.compile(r"tarif", re.I), max_row=header_row - 1):
        return c.text.strip(), c.ref
    return None, None


def extract_sheet(sheet: Sheet, start_no: int = 1) -> dict[str, list[Located]]:
    out: dict[str, list[Located]] = {t: [] for t in TABLES}
    tables = grid_tables(sheet)
    if not tables:
        return out
    footnotes = [c for c in sheet.find(FOOTNOTE_RE) if c.col == 1]
    minimum = next((c for c in footnotes if MINIMUM_RE.search(c.text)), None)
    validity_cells = sheet.find(VALIDITY_RE)
    sheet_validity = validity_cells[0] if validity_cells else None
    for offset, table in enumerate(tables):
        table_no = start_no + offset
        header_row = table["header_row"]
        validity = sheet.nearest_above(VALIDITY_RE, header_row)
        title_above = sheet.get(header_row - 1, 1)
        table_title = title_above if title_above and "tabelle" in title_above.text.lower() else None
        doc_title, doc_title_ref = _document_title(sheet, header_row)
        refs = {"header": table["header_cell"].ref}
        if validity:
            refs["validity"] = validity.ref
        if sheet_validity:
            refs["sheet_validity"] = sheet_validity.ref
        if minimum:
            refs["minimum"] = minimum.ref
        if doc_title_ref:
            refs["document_title"] = doc_title_ref
        out["extracted_tariff"].append(
            Located(
                values={
                    "table_no": table_no,
                    "orientation": table["orientation"],
                    "document_title_text": doc_title,
                    "table_title_text": table_title.text.strip() if table_title else None,
                    "validity_text": validity.text.strip() if validity else None,
                    "sheet_validity_text": sheet_validity.text.strip() if sheet_validity else None,
                    "minimum_text": MINIMUM_RE.search(minimum.text).group(1) if minimum else None,
                    "footnote_text": " | ".join(c.text.strip() for c in footnotes) or None,
                },
                source_ref=table["header_cell"].ref,
                sheet=sheet.name,
                refs=refs,
                confidence=1.0 if validity else 0.7,
            )
        )
        for (bi, zi), price in sorted(table["prices"].items()):
            bracket_text, bracket_cell = table["brackets"][bi]
            zone_text, zone_cell = table["zones"][zi]
            unit_cell = table["units"].get(bi)
            line_refs = {"price": price.ref, "zone": zone_cell.ref, "bracket": bracket_cell.ref}
            if unit_cell:
                line_refs["unit"] = unit_cell.ref
            out["extracted_tariff_line"].append(
                Located(
                    values={
                        "table_no": table_no,
                        "zone_text": zone_text,
                        "bracket_text": bracket_text,
                        "unit_text": unit_cell.text.strip() if unit_cell else None,
                        "price_text": price.text,
                        "price_value_type": price.value_type,
                    },
                    source_ref=price.ref,
                    sheet=sheet.name,
                    refs=line_refs,
                    confidence=1.0 if PRICE_LIKE_RE.match(price.text) else 0.5,
                )
            )
    return out


def extract(sheets: dict[str, Sheet]) -> dict[str, list[Located]]:
    """All price tables of a workbook; table numbers run across the whole workbook."""
    out: dict[str, list[Located]] = {t: [] for t in TABLES}
    for sheet in sheets.values():
        part = extract_sheet(sheet, start_no=len(out["extracted_tariff"]) + 1)
        for table, rows in part.items():
            out[table].extend(rows)
    return out
