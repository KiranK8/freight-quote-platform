"""Cost extractor: subcontractors, groupage purchase prices, FTL costs and cost extras.

Sheets: "Subunternehmer" (header ID / Name), "<SUBn> Stückgut <year>" (a price grid
like the standard price list; the subcontractor id is the first word of the sheet
name), "FTL Kosten" (header gültig ab / gültig bis / Fahrzeug / Entfernung / EUR je km)
and "Nebenkosten" (header Jahr / Leistung / Betrag / Einheit).
"""

from __future__ import annotations

import re

from ingestion.extractors.base import VALIDITY_RE, Located, Sheet, grid_tables

NAME = "cost"
VERSION = "1"
TABLES = (
    "extracted_subcontractor",
    "extracted_cost_rate",
    "extracted_ftl_cost",
    "extracted_cost_extra",
)
GRID_SHEET_RE = re.compile(r"^(?P<sub>SUB\d+)\s+St[üu]ckgut", re.I)


def _rows(sheet: Sheet, header: int, labels: dict[str, str]):
    cols = {field: sheet.column_starting(header, label) for field, label in labels.items()}
    first = next(iter(cols.values()))
    r = header + 1
    while sheet.text(r, first):
        cells = {field: sheet.get(r, col) for field, col in cols.items() if col}
        yield cells
        r += 1


def _located(cells: dict, sheet: Sheet, main: str) -> Located:
    values = {f: (c.text.strip() if c else None) for f, c in cells.items()}
    refs = {f.removesuffix("_text"): c.ref for f, c in cells.items() if c}
    complete = all(c is not None for c in cells.values())
    return Located(
        values=values,
        source_ref=cells[main].ref,
        sheet=sheet.name,
        refs=refs,
        confidence=1.0 if complete else 0.6,
    )


def extract(sheets: dict[str, Sheet]) -> dict[str, list[Located]]:
    out: dict[str, list[Located]] = {t: [] for t in TABLES}
    for sheet in sheets.values():
        header = sheet.header_row("ID", "Name")
        if header is not None:
            labels = {"sub_id_text": "ID", "name_text": "Name", "areas_text": "PLZ-Bereiche"}
            for cells in _rows(sheet, header, labels):
                out["extracted_subcontractor"].append(_located(cells, sheet, "sub_id_text"))

        m = GRID_SHEET_RE.match(sheet.name)
        if m:
            validity = next(iter(sheet.find(VALIDITY_RE)), None)
            for table in grid_tables(sheet):
                for (bi, zi), cost in sorted(table["prices"].items()):
                    bracket_text, bracket_cell = table["brackets"][bi]
                    zone_text, zone_cell = table["zones"][zi]
                    unit = table["units"].get(bi)
                    refs = {"cost": cost.ref, "zone": zone_cell.ref, "bracket": bracket_cell.ref}
                    if unit:
                        refs["unit"] = unit.ref
                    if validity:
                        refs["validity"] = validity.ref
                    out["extracted_cost_rate"].append(
                        Located(
                            values={
                                "sub_id_text": m.group("sub"),
                                "validity_text": validity.text.strip() if validity else None,
                                "zone_text": zone_text,
                                "bracket_text": bracket_text,
                                "unit_text": unit.text.strip() if unit else None,
                                "cost_text": cost.text,
                            },
                            source_ref=cost.ref,
                            sheet=sheet.name,
                            refs=refs,
                            confidence=1.0 if validity else 0.7,
                        )
                    )

        header = sheet.header_row("gültig ab", "gültig bis")
        if header is not None:
            labels = {
                "valid_from_text": "gültig ab",
                "valid_to_text": "gültig bis",
                "vehicle_text": "Fahrzeug",
                "km_band_text": "Entfernung",
                "cost_text": "EUR je km",
            }
            for cells in _rows(sheet, header, labels):
                out["extracted_ftl_cost"].append(_located(cells, sheet, "cost_text"))

        header = sheet.header_row("Jahr", "Leistung")
        if header is not None:
            labels = {
                "year_text": "Jahr",
                "name_text": "Leistung",
                "value_text": "Betrag",
                "unit_text": "Einheit",
            }
            for cells in _rows(sheet, header, labels):
                out["extracted_cost_extra"].append(_located(cells, sheet, "value_text"))
    return out
