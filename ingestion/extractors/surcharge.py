"""Surcharge catalogue extractor: one row per catalogue line and sheet (version).

The table starts at the header row with "Zuschlag" and "Betrag"; columns are found by
their header text, so their order may change. The validity is the sheet text with
"gültig".
"""

from __future__ import annotations

from ingestion.extractors.base import VALIDITY_RE, Located, Sheet

NAME = "surcharge"
VERSION = "1"
TABLES = ("extracted_surcharge",)

COLUMNS = {
    "name_text": "Zuschlag",
    "value_text": "Betrag",
    "unit_text": "Einheit",
    "basis_text": "Berechnungsgrundlage",
    "condition_text": "Bedingungen",
    "minimum_text": "Mindestbetrag",
}


def extract(sheets: dict[str, Sheet]) -> dict[str, list[Located]]:
    out: dict[str, list[Located]] = {"extracted_surcharge": []}
    for sheet in sheets.values():
        header = sheet.header_row("Zuschlag", "Betrag")
        if header is None:
            continue
        validity_cells = sheet.find(VALIDITY_RE, max_row=header - 1)
        validity = validity_cells[0] if validity_cells else None
        cols = {field: sheet.column_starting(header, label) for field, label in COLUMNS.items()}
        r = header + 1
        while sheet.text(r, cols["name_text"]):
            values = {"validity_text": validity.text.strip() if validity else None}
            refs = {"validity": validity.ref} if validity else {}
            for field, col in cols.items():
                cell = sheet.get(r, col) if col else None
                values[field] = cell.text if cell else None
                if cell:
                    refs[field.removesuffix("_text")] = cell.ref
            complete = values["value_text"] is not None and validity is not None
            out["extracted_surcharge"].append(
                Located(
                    values=values,
                    source_ref=sheet.get(r, cols["name_text"]).ref,
                    sheet=sheet.name,
                    refs=refs,
                    confidence=1.0 if complete else 0.6,
                )
            )
            r += 1
    return out
