"""Readers: turn one source file into records for its level 1 bronze table.

A reader only copies what is in the file. It does not interpret numbers, dates or
layouts: CSV values stay exactly as written (also trailing spaces), fixed-width values
lose only their padding, Excel cells are stored one by one with their type and number
format, documents paragraph by paragraph (Word) or line by line (PDF) plus every table
cell. Every record comes with the original as raw_payload.

A file that cannot be read raises SourceFormatError with a message for the load log.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ingestion.catalogue import Source


class SourceFormatError(Exception):
    """The file cannot be read as the catalogue describes it."""


@dataclass
class ReadResult:
    records: list[dict[str, Any]] = field(default_factory=list)  # bronze column -> value
    payloads: list[dict[str, Any]] = field(default_factory=list)  # original row as JSON
    columns: list[str] = field(default_factory=list)  # bronze columns written
    reader: str = ""


def _decode(path: Path, encoding: str) -> str:
    try:
        return path.read_bytes().decode(encoding)
    except UnicodeDecodeError as exc:
        raise SourceFormatError(f"not valid {encoding} at byte {exc.start}") from exc


def read_csv(path: Path, source: Source) -> ReadResult:
    text = _decode(path, source.encoding or "utf-8")
    if text.startswith("﻿"):
        text = text[1:]
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=source.delimiter or ";"))
    if not rows:
        raise SourceFormatError("file is empty")
    header = rows[0]
    if sorted(header) != sorted(source.columns):
        extra = sorted(set(header) - set(source.columns))
        missing = sorted(set(source.columns) - set(header))
        raise SourceFormatError(
            f"header does not match the catalogue (unexpected {extra}, missing {missing})"
        )
    columns = [source.columns[h] for h in header]
    result = ReadResult(columns=columns, reader="csv")
    for number, row in enumerate(rows[1:], start=2):
        if not row:
            continue
        if len(row) != len(header):
            raise SourceFormatError(f"line {number}: {len(row)} fields, expected {len(header)}")
        result.records.append(dict(zip(columns, row, strict=True)))
        result.payloads.append({"line": number, **dict(zip(header, row, strict=True))})
    return result


def read_fixed_width(path: Path, source: Source) -> ReadResult:
    layout = source.layout_spec
    if layout is None:
        raise SourceFormatError(f"no layout for source {source.name}")
    lines = _decode(path, source.encoding or "cp1252").splitlines()
    names = [c.name for c in layout.columns]
    columns = [source.columns[n] for n in names]
    result = ReadResult(columns=columns, reader="fixed_width")
    for number, line in enumerate(lines[layout.header_lines :], start=layout.header_lines + 1):
        if not line.strip():
            continue
        values = [line[c.start - 1 : c.start - 1 + c.width].strip() for c in layout.columns]
        result.records.append(dict(zip(columns, values, strict=True)))
        result.payloads.append(
            {"line": number, "text": line, **dict(zip(names, values, strict=True))}
        )
    return result


def _cell_text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, dt.datetime | dt.date):
        return value.isoformat()
    return str(value)


def read_xlsx_cells(path: Path, source: Source) -> ReadResult:
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        workbook = load_workbook(path, data_only=False)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError) as exc:
        raise SourceFormatError(f"not a readable Excel file ({type(exc).__name__}: {exc})") from exc
    columns = [
        "sheet",
        "cell_ref",
        "row_idx",
        "col_idx",
        "raw_value",
        "value_type",
        "number_format",
        "merged_range",
    ]
    result = ReadResult(columns=columns, reader="xlsx_cells")
    for ws in workbook.worksheets:
        merged = {str(r).split(":")[0]: str(r) for r in ws.merged_cells.ranges}
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is None or getattr(cell, "coordinate", None) is None:
                    continue
                record = {
                    "sheet": ws.title,
                    "cell_ref": cell.coordinate,
                    "row_idx": cell.row,
                    "col_idx": cell.column,
                    "raw_value": _cell_text(cell.value),
                    "value_type": cell.data_type if cell.data_type in "nsdbf" else "s",
                    "number_format": cell.number_format,
                    "merged_range": merged.get(cell.coordinate),
                }
                result.records.append(record)
                result.payloads.append(record)
    return result


DOCUMENT_COLUMNS = [
    "page",
    "block_no",
    "block_type",
    "style",
    "text",
    "table_no",
    "table_row",
    "table_col",
]


def _block(page, block_no, block_type, text, style=None, table=None) -> dict[str, Any]:
    t_no, t_row, t_col = table or (None, None, None)
    return {
        "page": page,
        "block_no": block_no,
        "block_type": block_type,
        "style": style,
        "text": text,
        "table_no": t_no,
        "table_row": t_row,
        "table_col": t_col,
    }


def read_docx_blocks(path: Path) -> ReadResult:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = Document(str(path))
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
        raise SourceFormatError(f"not a readable Word file ({type(exc).__name__}: {exc})") from exc
    result = ReadResult(columns=DOCUMENT_COLUMNS, reader="docx_text")
    block_no, table_no = 0, 0
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            paragraph = Paragraph(child, doc)
            block_no += 1
            style = paragraph.style.name if paragraph.style is not None else None
            kind = "HEADING" if style and style.startswith(("Heading", "Title")) else "PARAGRAPH"
            result.records.append(_block(1, block_no, kind, paragraph.text, style))
        elif tag == "tbl":
            block_no += 1
            table_no += 1
            for r, row in enumerate(Table(child, doc).rows, start=1):
                for c, cell in enumerate(row.cells, start=1):
                    result.records.append(
                        _block(1, block_no, "TABLE_CELL", cell.text, table=(table_no, r, c))
                    )
    result.payloads = [dict(r) for r in result.records]
    return result


def read_pdf_blocks(path: Path) -> ReadResult:
    import pdfplumber
    from pdfminer.pdfparser import PDFSyntaxError

    result = ReadResult(columns=DOCUMENT_COLUMNS, reader="pdf_text_tables")
    try:
        pdf = pdfplumber.open(path)
    except (PDFSyntaxError, OSError, ValueError) as exc:
        raise SourceFormatError(f"not a readable PDF ({type(exc).__name__}: {exc})") from exc
    with pdf:
        block_no, table_no = 0, 0
        for page_no, page in enumerate(pdf.pages, start=1):
            tables = page.find_tables()
            boxes = [t.bbox for t in tables]
            items: list[tuple[float, str, Any]] = []
            for line in page.extract_text_lines():
                inside = any(b[1] - 1 <= line["top"] <= b[3] + 1 for b in boxes)
                if not inside:
                    items.append((line["top"], "LINE", line["text"]))
            for t in tables:
                items.append((t.bbox[1], "TABLE", t.extract()))
            for _, kind, content in sorted(items, key=lambda i: i[0]):
                block_no += 1
                if kind == "LINE":
                    result.records.append(_block(page_no, block_no, "LINE", content))
                    continue
                table_no += 1
                for r, row in enumerate(content, start=1):
                    for c, value in enumerate(row, start=1):
                        result.records.append(
                            _block(
                                page_no, block_no, "TABLE_CELL", value or "", table=(table_no, r, c)
                            )
                        )
    result.payloads = [dict(r) for r in result.records]
    return result


def read_document(path: Path, source: Source) -> ReadResult:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return read_docx_blocks(path)
    if suffix == ".pdf":
        return read_pdf_blocks(path)
    raise SourceFormatError(f"no document reader for {suffix}")


GEONAMES_DATA_FILE = "DE.txt"
GEONAMES_COLUMNS = [
    "country_code",
    "postal_code",
    "place_name",
    "admin_name1",
    "admin_code1",
    "admin_name2",
    "admin_code2",
    "admin_name3",
    "admin_code3",
    "latitude",
    "longitude",
    "accuracy",
]


def read_geonames_zip(path: Path, source: Source) -> ReadResult:
    """DE.txt from the GeoNames zip: UTF-8, tab separated, no header, 12 columns."""
    try:
        with zipfile.ZipFile(path) as z:
            text = z.read(GEONAMES_DATA_FILE).decode("utf-8")
    except (KeyError, zipfile.BadZipFile) as exc:
        raise SourceFormatError(f"cannot read {GEONAMES_DATA_FILE} ({exc})") from exc
    rows = [line.split("\t") for line in text.splitlines() if line]
    bad = [i for i, row in enumerate(rows, start=1) if len(row) != len(GEONAMES_COLUMNS)]
    if bad:
        raise SourceFormatError(
            f"{len(bad)} row(s) do not have {len(GEONAMES_COLUMNS)} columns, first at line "
            f"{bad[0]}; the file format may have changed"
        )
    result = ReadResult(columns=GEONAMES_COLUMNS, reader="geonames_zip")
    for row in rows:
        record = dict(zip(GEONAMES_COLUMNS, row, strict=True))
        result.records.append(record)
        result.payloads.append(record)
    return result


READERS = {
    "csv": read_csv,
    "fixed_width": read_fixed_width,
    "xlsx_cells": read_xlsx_cells,
    "document": read_document,
    "geonames_zip": read_geonames_zip,
}


def read_file(path: Path, source: Source) -> ReadResult:
    """Read one file with the reader of its source."""
    try:
        return READERS[source.reader](path, source)
    except PermissionError as exc:
        raise SourceFormatError(
            "cannot open the file: it is open in another program or locked "
            "(close it, e.g. in Excel, and run the load again)"
        ) from exc
