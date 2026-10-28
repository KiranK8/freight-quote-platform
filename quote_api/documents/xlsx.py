"""The quote as an Excel workbook (openpyxl), German or English.

Sheet "Angebot" / "Quote" (top to bottom): header with the company and the quote
number, the client block, the shipment details, the charge table
(Description | Basis | Rate | Quantity | Unit | Currency | Amount) and the totals.
Amounts are FORMULAS, so the customer can follow every number:
  Amount    = ROUND(Rate x Quantity, 2)          (flat, per 100 kg, per km, per pallet ...)
            = ROUND(Rate / 100 x Quantity, 2)    (percent lines: diesel, toll, discount ...)
  Subtotal  = SUM(amounts)
  VAT       = ROUND(Subtotal x VAT rate, 2)
  Total     = Subtotal + VAT
The rounding is the same as the engine's (half away from zero, to the cent), so the
formulas give exactly the stored amounts; tests evaluate them and compare (pycel).
A hidden sheet "_meta" holds quote number, version, language and a SHA-256 of the
stored numbers, so a returned file can be matched to its quote.
"""

from __future__ import annotations

import hashlib
import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from quote_api.documents.data import DocumentData, date_text

ACCENT = PatternFill("solid", fgColor="F2C200")  # header band (yellow)
LIGHT = PatternFill("solid", fgColor="FFF4C2")
BOLD = Font(bold=True)
TITLE = Font(bold=True, size=16)
THIN = Side(style="thin", color="999999")
MONEY = '#,##0.00 "EUR"'
NUMBER = "#,##0.000"
RATE = "#,##0.0000"
SHEET_NAME = {"de": "Angebot", "en": "Quote"}
COLUMNS = ("description", "basis", "rate", "quantity", "unit", "currency", "amount")
WIDTHS = (46, 16, 12, 12, 14, 10, 16)


def content_hash(data: DocumentData) -> str:
    """SHA-256 of what the document states (number, version, lines, totals)."""
    parts = [data.quote_no, str(data.version), data.language]
    parts += [f"{x.description}|{x.rate}|{x.quantity}|{x.amount}" for x in data.lines]
    parts += [str(data.net), str(data.vat_rate), str(data.vat), str(data.gross)]
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def build(data: DocumentData) -> bytes:
    lb = data.labels
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_NAME[data.language]
    for i, width in enumerate(WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width

    # header
    ws["A1"] = data.company.get("name") or ""
    ws["A1"].font = TITLE
    for col in range(1, 8):
        ws.cell(row=1, column=col).fill = ACCENT
    ws["A2"] = " · ".join(
        x
        for x in (
            data.company.get("street"),
            f"{data.company.get('plz') or ''} {data.company.get('city') or ''}".strip(),
            data.company.get("email"),
        )
        if x
    )
    ws["F1"] = lb["title"]
    ws["F1"].font = TITLE
    row = 4
    for key, value in (
        ("quote_no", data.quote_no),
        ("version", data.version),
        ("issue_date", date_text(data.issue_date, data.language)),
        ("valid_until", date_text(data.valid_until, data.language)),
        ("reference", data.customer_reference or ""),
    ):
        ws.cell(row=row, column=5, value=lb[key]).font = BOLD
        ws.cell(row=row, column=7, value=value).alignment = Alignment(horizontal="right")
        row += 1

    # client
    ws.cell(row=4, column=1, value=lb["client"]).font = BOLD
    r = 5
    if data.customer_no:
        ws.cell(row=r, column=1, value=f"{lb['customer_no']}: {data.customer_no}")
        r += 1
    for text in data.customer_lines:
        ws.cell(row=r, column=1, value=text)
        r += 1

    # shipment details
    row = max(row, r) + 1
    ws.cell(row=row, column=1, value=lb["shipment_details"]).font = BOLD
    row += 1
    details = [
        (lb["service"], data.service_level),
        (lb["pickup"], data.pickup),
        (lb["pickup_date"], date_text(data.pickup_date, data.language)),
        (lb["delivery"], data.delivery),
        (lb["goods"], "; ".join(data.goods)),
    ]
    if data.chargeable_text:
        details.append((lb["chargeable"], data.chargeable_text))
    for key, value in details:
        ws.cell(row=row, column=1, value=key)
        ws.cell(row=row, column=2, value=value)
        row += 1

    # charge table
    row += 1
    ws.cell(row=row, column=1, value=lb["charges"]).font = BOLD
    row += 1
    head = row
    for col, key in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=row, column=col, value=lb[key])
        cell.font = BOLD
        cell.fill = LIGHT
        cell.border = Border(bottom=THIN)
    first = row + 1
    for line in data.lines:
        row += 1
        ws.cell(row=row, column=1, value=line.description)
        ws.cell(row=row, column=2, value=line.basis_text)
        ws.cell(row=row, column=3, value=float(line.rate)).number_format = RATE
        ws.cell(row=row, column=4, value=float(line.quantity)).number_format = NUMBER
        ws.cell(row=row, column=5, value=line.unit)
        ws.cell(row=row, column=6, value="EUR")
        formula = (
            f"=ROUND(C{row}/100*D{row},2)"
            if line.basis == "PERCENT"
            else f"=ROUND(C{row}*D{row},2)"
        )
        ws.cell(row=row, column=7, value=formula).number_format = MONEY
    last = row
    ws.auto_filter.ref = f"A{head}:G{last}"

    # totals
    row += 2
    subtotal, vat_rate, vat, total = row, row + 1, row + 2, row + 3
    ws.cell(row=subtotal, column=5, value=lb["subtotal"]).font = BOLD
    ws.cell(row=subtotal, column=7, value=f"=SUM(G{first}:G{last})").number_format = MONEY
    ws.cell(row=vat_rate, column=5, value=lb["vat_rate"])
    ws.cell(row=vat_rate, column=6, value=float(data.vat_rate / 100)).number_format = "0%"
    ws.cell(row=vat, column=5, value=lb["vat"].format(rate=f"{data.vat_rate:g}"))
    ws.cell(row=vat, column=7, value=f"=ROUND(G{subtotal}*F{vat_rate},2)").number_format = MONEY
    ws.cell(row=total, column=5, value=lb["total"]).font = BOLD
    cell = ws.cell(row=total, column=7, value=f"=G{subtotal}+G{vat}")
    cell.number_format = MONEY
    cell.font = BOLD
    cell.border = Border(top=THIN, bottom=THIN)

    # notes, terms, footer
    row = total + 2
    for title, items in ((lb["notes"], data.notes), (lb["terms"], data.terms)):
        if not items:
            continue
        ws.cell(row=row, column=1, value=title).font = BOLD
        row += 1
        for i, text in enumerate(items, start=1):
            cell = ws.cell(row=row, column=1, value=f"{i}. {text}")
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=7)
            ws.row_dimensions[row].height = 15 * (1 + len(text) // 110)
            row += 1
        row += 1
    for text in data.footer:
        ws.cell(row=row, column=1, value=text).font = Font(size=8, color="555555")
        row += 1

    ws.page_setup.orientation = "portrait"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{head}:{head}"

    # hidden metadata
    meta = wb.create_sheet("_meta")
    for i, (key, value) in enumerate(
        (
            ("quote_no", data.quote_no),
            ("version", data.version),
            ("language", data.language),
            ("content_sha256", content_hash(data)),
            ("total_cell", f"'{ws.title}'!G{total}"),
            ("created", date.today().isoformat()),
        ),
        start=1,
    ):
        meta.cell(row=i, column=1, value=key)
        meta.cell(row=i, column=2, value=value)
    meta.sheet_state = "hidden"

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
