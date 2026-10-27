"""Building blocks of the layout extractors.

An extractor gets the level 1 bronze rows of one file (Excel cells or document blocks)
and returns located values per target table. It never converts or judges a value:
"15,80", "bis 31.12.2026" and "8 v.H." stay text; dbt interprets them. Every value comes
with where it was found (refs) and how certain the location is (confidence).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# A weight bracket label: "1-30", "2.001-2.500 kg", "1-30 kg (je Sendung)", "bis 30 kg pauschal".
BRACKET_RE = re.compile(
    r"^\s*(?:bis\s+)?\d+(?:\.\d{3})*(?:\s*-\s*\d+(?:\.\d{3})*)?\s*(?:kg\b.*)?$", re.I
)
# A zone label in a header row: "Zone 7", "Z7".
ZONE_HEADER_RE = re.compile(r"^\s*(?:Zone|Z)\s*(\d{1,2})\s*$", re.I)
VALIDITY_RE = re.compile(r"g[üu]ltig", re.I)


@dataclass(frozen=True)
class Cell:
    sheet: str
    ref: str
    row: int
    col: int
    text: str
    value_type: str
    number_format: str | None = None
    merged_range: str | None = None


@dataclass
class Located:
    """One extracted row: values (text), where each was found, and a confidence."""

    values: dict[str, Any]
    source_ref: str
    sheet: str | None = None
    refs: dict[str, str] = field(default_factory=dict)
    confidence: float = 1.0


class Sheet:
    """The non-empty cells of one worksheet, addressable by row and column."""

    def __init__(self, name: str, cells: list[Cell]):
        self.name = name
        self.cells = {(c.row, c.col): c for c in cells}
        self.max_row = max((c.row for c in cells), default=0)
        self.max_col = max((c.col for c in cells), default=0)

    def get(self, row: int, col: int) -> Cell | None:
        return self.cells.get((row, col))

    def text(self, row: int, col: int) -> str:
        cell = self.get(row, col)
        return cell.text.strip() if cell else ""

    def row(self, row: int) -> list[Cell]:
        return sorted((c for (r, _), c in self.cells.items() if r == row), key=lambda c: c.col)

    def find(self, pattern: re.Pattern | str, max_row: int | None = None) -> list[Cell]:
        regex = re.compile(pattern) if isinstance(pattern, str) else pattern
        found = [c for c in self.cells.values() if regex.search(c.text)]
        if max_row is not None:
            found = [c for c in found if c.row <= max_row]
        return sorted(found, key=lambda c: (c.row, c.col))

    def header_row(self, *labels: str) -> int | None:
        """First row that contains all labels as whole cell texts (case-insensitive)."""
        wanted = {label.lower() for label in labels}
        rows: dict[int, set[str]] = {}
        for (r, _), c in self.cells.items():
            rows.setdefault(r, set()).add(c.text.strip().lower())
        hits = [r for r, texts in rows.items() if wanted <= texts]
        return min(hits) if hits else None

    def column_of(self, row: int, label: str) -> int | None:
        for c in self.row(row):
            if c.text.strip().lower() == label.lower():
                return c.col
        return None

    def column_starting(self, row: int, prefix: str) -> int | None:
        for c in self.row(row):
            if c.text.strip().lower().startswith(prefix.lower()):
                return c.col
        return None

    def nearest_above(self, pattern: re.Pattern, row: int) -> Cell | None:
        """The matching cell closest above the given row."""
        found = [c for c in self.find(pattern) if c.row < row]
        return max(found, key=lambda c: (c.row, -c.col)) if found else None


def sheets_from_rows(rows: list[tuple]) -> dict[str, Sheet]:
    """Rows of bronze.raw_excel_cell (sheet, cell_ref, row_idx, col_idx, raw_value,
    value_type, number_format, merged_range) -> sheets in workbook order."""
    by_sheet: dict[str, list[Cell]] = {}
    for sheet, ref, row, col, raw, vtype, fmt, merged in rows:
        by_sheet.setdefault(sheet, []).append(Cell(sheet, ref, row, col, raw, vtype, fmt, merged))
    return {name: Sheet(name, cells) for name, cells in by_sheet.items()}


@dataclass(frozen=True)
class Block:
    page: int
    block_no: int
    block_type: str
    text: str
    table_no: int | None = None
    table_row: int | None = None
    table_col: int | None = None


def blocks_from_rows(rows: list[tuple]) -> list[Block]:
    """Rows of bronze.raw_document_block (page, block_no, block_type, text, table_no,
    table_row, table_col) -> blocks in document order."""
    return [Block(*r) for r in sorted(rows, key=lambda r: (r[1], r[5] or 0, r[6] or 0))]


def grid_tables(sheet: Sheet) -> list[dict[str, Any]]:
    """Find price grids (zone x weight bracket) on a sheet.

    ZONES_IN_COLUMNS: a header row with at least three zone labels ("Zone 7", "Z7"); the
    bracket labels are in the column left of the zones with the most bracket matches;
    the table runs down while the rows have a bracket label. Several header rows on one
    sheet are several tables.
    ZONES_IN_ROWS: a cell "Zone" with zone numbers below it and bracket labels to its
    right in the same row.
    Returns per table: orientation, header row, zones {index: (label, cell)}, brackets
    {index: (label, cell)}, unit cells {bracket index: cell}, price cells
    {(bracket index, zone index): cell}.
    """
    tables = []
    rows_with_zones: dict[int, list[Cell]] = {}
    for c in sheet.cells.values():
        if ZONE_HEADER_RE.match(c.text):
            rows_with_zones.setdefault(c.row, []).append(c)
    for header, zone_cells in sorted(rows_with_zones.items()):
        if len(zone_cells) < 3:
            continue
        zone_cells.sort(key=lambda c: c.col)
        first_zone_col = zone_cells[0].col
        best_col, best_hits = None, 0
        for col in range(1, first_zone_col):
            hits = 0
            r = header + 1
            while BRACKET_RE.match(sheet.text(r, col)):
                hits += 1
                r += 1
            if hits > best_hits:
                best_col, best_hits = col, hits
        if best_col is None:
            continue
        unit_col = sheet.column_of(header, "Einheit")
        table = {
            "orientation": "ZONES_IN_COLUMNS",
            "header_row": header,
            "header_cell": zone_cells[0],
            "zones": {},
            "brackets": {},
            "units": {},
            "prices": {},
        }
        for zi, zc in enumerate(zone_cells):
            table["zones"][zi] = (zc.text.strip(), zc)
        for bi in range(best_hits):
            r = header + 1 + bi
            table["brackets"][bi] = (sheet.text(r, best_col), sheet.get(r, best_col))
            if unit_col and sheet.get(r, unit_col):
                table["units"][bi] = sheet.get(r, unit_col)
            for zi, zc in enumerate(zone_cells):
                cell = sheet.get(r, zc.col)
                if cell is not None:
                    table["prices"][(bi, zi)] = cell
        tables.append(table)

    for c in sorted(sheet.cells.values(), key=lambda c: (c.row, c.col)):
        if c.text.strip().lower() != "zone":
            continue
        bracket_cells = [x for x in sheet.row(c.row) if x.col > c.col and BRACKET_RE.match(x.text)]
        zone_rows = []
        r = c.row + 1
        while re.match(r"^\s*\d{1,2}\s*$", sheet.text(r, c.col)):
            zone_rows.append(sheet.get(r, c.col))
            r += 1
        if len(bracket_cells) < 3 or len(zone_rows) < 3:
            continue
        table = {
            "orientation": "ZONES_IN_ROWS",
            "header_row": c.row,
            "header_cell": c,
            "zones": {},
            "brackets": {},
            "units": {},
            "prices": {},
        }
        for zi, zc in enumerate(zone_rows):
            table["zones"][zi] = (zc.text.strip(), zc)
        for bi, bc in enumerate(bracket_cells):
            table["brackets"][bi] = (bc.text.strip(), bc)
            for zi, zc in enumerate(zone_rows):
                cell = sheet.get(zc.row, bc.col)
                if cell is not None:
                    table["prices"][(bi, zi)] = cell
        tables.append(table)
    return sorted(tables, key=lambda t: t["header_row"])


def last_row(table: dict[str, Any]) -> int:
    return max(c.row for c in table["prices"].values())
