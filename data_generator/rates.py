"""Full truck load (FTL) and part load rates, versions 2025, 2026 and 2027.

FTL: price per km by vehicle and distance band, with a minimum price. Part load: price per
loading metre by distance band. 2025 = 2026 / 1.035.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font

from data_generator.common import (
    D,
    Output,
    fixed_datetime,
    money,
    price_versions,
    validity_text,
    xlsx_bytes,
)
from data_generator.model import FtlRate, PartLoadRate

FILE = "rates/ftl_part_load.xlsx"


def _scale(cfg: dict[str, Any], label: str, value: str) -> Decimal:
    """2026 as configured; 2025 = 2026 / increase_2026; 2027 = 2026 x rates_increase."""
    if label == "2025":
        return money(D(value) / D(cfg["tariffs"]["increase_2026"]))
    if label == "2027":
        return money(D(value) * D(cfg["year_2027"]["rates_increase"]))
    return money(D(value))


def build_rates(cfg: dict[str, Any]) -> tuple[list[FtlRate], list[PartLoadRate]]:
    f = cfg["ftl"]
    ftl, part = [], []
    for label, start, end in price_versions(cfg):
        for v in f["vehicles"]:
            for (km_from, km_to), per_km in zip(f["km_bands"], v["per_km"], strict=True):
                ftl.append(
                    FtlRate(
                        start,
                        end,
                        v["code"],
                        km_from,
                        km_to,
                        _scale(cfg, label, per_km),
                        _scale(cfg, label, v["min_price"]),
                    )
                )
        for (km_from, km_to), per_ldm in zip(f["km_bands"], f["part_load_per_ldm"], strict=True):
            part.append(PartLoadRate(start, end, km_from, km_to, _scale(cfg, label, per_ldm)))
    return ftl, part


def km_label(km_from: int, km_to: int | None) -> str:
    return (
        f"über {km_from} km" if km_to is None else f"{km_from + (1 if km_from else 0)}-{km_to} km"
    )


def render_rates(
    cfg: dict[str, Any], ftl: list[FtlRate], part: list[PartLoadRate], company: dict
) -> Output:
    bold = Font(bold=True)
    wb = Workbook()
    wb.remove(wb.active)
    for label, start, end in price_versions(cfg):
        validity = validity_text(start, end)
        rows = [r for r in ftl if r.valid_from == start]
        bands = sorted({(r.km_from, r.km_to) for r in rows}, key=lambda b: b[0])
        ws = wb.create_sheet(f"FTL {label}")
        ws["A1"] = company["name"]
        ws["A2"] = f"Komplettladungen (FTL) – Preise in EUR je km, {validity}"
        ws["A2"].font = bold
        ws.cell(4, 1, "Fahrzeug").font = bold
        for k, band in enumerate(bands):
            ws.cell(4, 2 + k, km_label(*band)).font = bold
        ws.cell(4, 2 + len(bands), "Mindestpreis EUR").font = bold
        vehicles = list(dict.fromkeys(r.vehicle for r in rows))
        for i, vehicle in enumerate(vehicles):
            ws.cell(5 + i, 1, vehicle)
            own = [r for r in rows if r.vehicle == vehicle]
            for k, band in enumerate(bands):
                rate = [r for r in own if (r.km_from, r.km_to) == band][0]
                ws.cell(5 + i, 2 + k, float(rate.price_per_km)).number_format = "0.00"
            ws.cell(5 + i, 2 + len(bands), float(own[0].min_price)).number_format = "#,##0.00"
        ws.cell(
            6 + len(vehicles),
            1,
            "Preis = Entfernung (Straßen-km) x Satz der Entfernungsstufe, mindestens Mindestpreis.",
        )

        ws = wb.create_sheet(f"Teilladung {label}")
        ws["A1"] = company["name"]
        ws["A2"] = f"Teilladungen – Preise in EUR je Lademeter, {validity}"
        ws["A2"].font = bold
        ws.cell(4, 1, "Entfernung").font = bold
        ws.cell(4, 2, "EUR je Lademeter").font = bold
        for i, r in enumerate(x for x in part if x.valid_from == start):
            ws.cell(5 + i, 1, km_label(r.km_from, r.km_to))
            ws.cell(5 + i, 2, float(r.price_per_ldm)).number_format = "0.00"
    out = Output()
    out.add(FILE, xlsx_bytes(wb, fixed_datetime(cfg), company["name"]))
    return out
