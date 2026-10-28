"""Read the quote number and totals from a downloaded quote document (PDF or Excel).

Prints JSON, e.g. {"kind": "pdf", "quote_no": "Q-2026-000012", "net": "498.12",
"vat": "94.64", "gross": "592.76"}. Used by the end-to-end tests to compare a download with
the page. ONLY for files this platform generated: pycel executes the formulas of a
workbook, and a crafted workbook could run code (CVE-2024-53924, no fixed pycel version;
pycel is a test tool and not part of the API image, docs/security.md):
  - PDF: the text (pdfplumber), the amounts after "Summe netto/Total net", "MwSt./VAT" and
    "Gesamt brutto/Total gross"
  - Excel: the formulas are calculated (pycel), the total cell is named in the hidden
    _meta sheet together with quote number and version

Usage (venv active):
    python scripts/read_quote_document.py <file.pdf|file.xlsx>
"""

from __future__ import annotations

import json
import re
import sys
import warnings
from decimal import Decimal
from pathlib import Path

AMOUNT = r"(-?[\d.,]+) EUR"
LABELS = {
    "net": r"(?:Summe netto|Total net)",
    "vat": r"(?:MwSt\.|VAT) [\d.,]+ %",
    "gross": r"(?:Gesamt brutto|Total gross)",
}


def _decimal(text: str) -> str:
    if "," in text and text.rfind(",") > text.rfind("."):  # German: 1.234,56
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", "")
    return str(Decimal(text).quantize(Decimal("0.01")))


def read_pdf(path: Path) -> dict:
    import pdfplumber

    with pdfplumber.open(path) as doc:
        text = "\n".join(page.extract_text() or "" for page in doc.pages)
    number = re.search(r"Q-\d{4}-\d{6}", text)
    out = {"kind": "pdf", "quote_no": number.group(0) if number else None}
    for key, label in LABELS.items():
        found = re.search(label + r"\s+" + AMOUNT, text)
        out[key] = _decimal(found.group(1)) if found else None
    return out


def read_xlsx(path: Path) -> dict:
    from openpyxl import load_workbook
    from pycel import ExcelCompiler

    meta = {r[0].value: r[1].value for r in load_workbook(path)["_meta"].iter_rows()}
    sheet, cell = meta["total_cell"].rsplit("!", 1)
    column, row = re.match(r"([A-Z]+)(\d+)\Z", cell).groups()
    excel = ExcelCompiler(filename=str(path))

    def value(r: int) -> str:
        return str(Decimal(str(excel.evaluate(f"{sheet}!{column}{r}"))).quantize(Decimal("0.01")))

    total = int(row)
    return {
        "kind": "xlsx",
        "quote_no": meta["quote_no"],
        "version": meta["version"],
        "net": value(total - 3),
        "vat": value(total - 1),
        "gross": value(total),
    }


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    path = Path(argv[0])
    warnings.simplefilter("ignore", DeprecationWarning)  # inside pycel
    result = read_pdf(path) if path.suffix.lower() == ".pdf" else read_xlsx(path)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
