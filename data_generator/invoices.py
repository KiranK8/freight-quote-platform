"""Invoices of the last 12 months (2025-11 to 2026-10): one line per shipment.

One invoice per customer and month, dated the last day of the month. 3-5 % of the lines
differ from the shipment's net total on purpose (forgotten discount, a surcharge charged
twice, a manual reduction); every deviation is logged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from data_generator.common import D, Output, Planted, csv_bytes, de_date, de_number, money, py_rng
from data_generator.shipments import Shipment


@dataclass
class InvoiceLine:
    invoice_no: str
    invoice_date: date
    customer_no: str
    shipment_no: str
    correct_net: Decimal
    net: Decimal
    vat: Decimal
    gross: Decimal
    deviation: str
    file: str


def month_end(d: date) -> date:
    nxt = d.replace(day=28) + timedelta(days=4)
    return nxt - timedelta(days=nxt.day)


def build_invoices(cfg: dict[str, Any], shipments: list[Shipment]) -> list[InvoiceLine]:
    inv = cfg["invoices"]
    rng = py_rng(cfg["seed"], "invoices")
    y, m = (int(x) for x in str(cfg["history"]["invoices_from"]).split("-"))
    first = date(y, m, 1)
    vat_pct = D(inv["vat_pct"])
    billed = sorted(
        (s for s in shipments if s.ship_date >= first),
        key=lambda s: (s.ship_date.replace(day=1), s.customer_no, s.shipment_no),
    )
    count = round(inv["deviation_share"] * len(billed))
    deviating = {s.shipment_no for s in rng.sample(billed, count)}
    types = inv["deviation_types"]
    lines = []
    for s in billed:
        r = s.result
        correct = r.net_total
        net, deviation = correct, ""
        if s.shipment_no in deviating:
            deviation = rng.choices(sorted(types), [types[k] for k in sorted(types)])[0]
            if deviation == "FORGOTTEN_DISCOUNT" and r.discount == 0:
                deviation = "MANUAL_REDUCTION"
            if deviation == "FORGOTTEN_DISCOUNT":
                net = correct + r.discount
            elif deviation == "DOUBLE_SURCHARGE":
                net = correct + (max(r.extras.values()) if r.extras else r.diesel)
            else:
                net = money(correct * (1 - D(inv["manual_reduction_pct"]) / 100))
        vat = money(net * vat_pct / 100)
        month = s.ship_date.replace(day=1)
        lines.append(
            InvoiceLine(
                invoice_no=f"RE{month:%Y%m}-{s.customer_no}",
                invoice_date=month_end(month),
                customer_no=s.customer_no,
                shipment_no=s.shipment_no,
                correct_net=correct,
                net=net,
                vat=vat,
                gross=net + vat,
                deviation=deviation,
                file=f"invoices/invoices_{month:%Y-%m}.csv",
            )
        )
    return lines


HANDLING = {
    "FORGOTTEN_DISCOUNT": "invoice above agreed price: contract discount missing",
    "DOUBLE_SURCHARGE": "invoice above agreed price: one surcharge charged twice",
    "MANUAL_REDUCTION": "invoice below agreed price: manual reduction (10 %)",
}


def render_invoices(lines: list[InvoiceLine]) -> Output:
    out = Output()
    header = [
        "Rechnungsnr",
        "Rechnungsdatum",
        "Kundennummer",
        "Sendungsnr",
        "Netto",
        "MwSt",
        "Brutto",
    ]
    files: dict[str, list[InvoiceLine]] = {}
    for ln in lines:
        files.setdefault(ln.file, []).append(ln)
    for f in sorted(files):
        rows = []
        for ln in files[f]:
            rows.append(
                [
                    ln.invoice_no,
                    de_date(ln.invoice_date),
                    ln.customer_no,
                    ln.shipment_no,
                    de_number(ln.net),
                    de_number(ln.vat),
                    de_number(ln.gross),
                ]
            )
            if ln.deviation:
                out.planted.append(
                    Planted(
                        f,
                        f"line {len(rows) + 1}, column Netto",
                        f"INVOICE_{ln.deviation}",
                        str(ln.net),
                        str(ln.correct_net),
                        HANDLING[ln.deviation],
                    )
                )
        out.add(f, csv_bytes(header, rows))
    return out
