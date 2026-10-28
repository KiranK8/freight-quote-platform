"""Subcontractor costs: groupage cost per zone and bracket, FTL cost per km, cost extras.

Three invented subcontractors, each serving postcode areas by first digit. Groupage cost
= standard sell price x the subcontractor's factor (about 75-80 %); with factor 0.7532 the
cost for zone 7, 2001-2500 kg in 2026 is 11.90 per 100 kg. FTL cost = sell price per km x
0.75. Versions 2025 and 2026 like the price lists; 2027 (phase 8) = 2026 x cost_increase
(1.025), the insurance premium % unchanged.
"""

from __future__ import annotations

from datetime import timedelta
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
from data_generator.model import CostExtra, CostLine, FtlCost, FtlRate, Subcontractor, Tariff
from data_generator.rates import km_label
from data_generator.tariffs import bracket_label

FILE = "costs/subcontractor_costs.xlsx"
EXTRA_NAMES = {
    "AVIS": ("Avisierung", "EUR/Sendung"),
    "TAIL_LIFT": ("Hebebühne", "EUR je Stopp"),
    "PALLET_EXCHANGE": ("Palettentausch", "EUR/Palette"),
    "ADR": ("Gefahrgut", "EUR/100 kg"),
    "ISLAND": ("Insel", "EUR/Sendung"),
    "INSURANCE_PCT": ("Versicherungsprämie", "% Warenwert"),
}


def build_costs(cfg: dict[str, Any], tariffs: list[Tariff], ftl: list[FtlRate]):
    c = cfg["costs"]
    increase = D(cfg["tariffs"]["increase_2026"])
    subs = [
        Subcontractor(s["id"], s["name"], D(s["factor"]), tuple(s["areas"]))
        for s in c["subcontractors"]
    ]
    later = {start for label, start, _ in price_versions(cfg) if label == "2027"}
    cost_up = D(cfg["year_2027"]["cost_increase"]) if later else D(1)
    lines = []
    standard = sorted((t for t in tariffs if t.owner == "STANDARD"), key=lambda t: t.valid_from)
    for t in standard:
        if t.valid_from in later:
            continue  # 2027: from the 2026 cost below
        for s in subs:
            for ln in t.lines:
                lines.append(
                    CostLine(
                        s.sub_id,
                        t.valid_from,
                        t.valid_to,
                        ln.zone,
                        ln.kg_from,
                        ln.kg_to,
                        ln.unit,
                        money(ln.price * s.factor),
                    )
                )
    for t in standard:
        if t.valid_from not in later:
            continue
        before = [ln for ln in lines if ln.valid_to == t.valid_from]
        lines += [
            CostLine(
                ln.sub_id,
                t.valid_from,
                t.valid_to,
                ln.zone,
                ln.kg_from,
                ln.kg_to,
                ln.unit,
                money(ln.cost * cost_up),
            )
            for ln in before
        ]
    ftl_costs = [
        FtlCost(
            r.valid_from,
            r.valid_to,
            r.vehicle,
            r.km_from,
            r.km_to,
            money(r.price_per_km * D(c["ftl_cost_factor"])),
        )
        for r in ftl
        if r.valid_from not in later
    ]
    for r in ftl:
        if r.valid_from in later:
            prev = [
                x
                for x in ftl_costs
                if x.valid_to == r.valid_from and (x.vehicle, x.km_from) == (r.vehicle, r.km_from)
            ][0]
            ftl_costs.append(
                FtlCost(
                    r.valid_from,
                    r.valid_to,
                    r.vehicle,
                    r.km_from,
                    r.km_to,
                    money(prev.cost_per_km * cost_up),
                )
            )
    extras = []
    for label, start, end in price_versions(cfg):
        for code, value in c["extras_2026"].items():
            v = D(value)
            if label == "2025" and code != "INSURANCE_PCT":
                v = money(v / increase)
            if label == "2027" and code != "INSURANCE_PCT":
                v = money(v * cost_up)
            extras.append(CostExtra(start, end, code, v, EXTRA_NAMES[code][1]))
    return subs, lines, ftl_costs, extras


def render_costs(
    cfg,
    subs: list[Subcontractor],
    lines: list[CostLine],
    ftl_costs: list[FtlCost],
    extras: list[CostExtra],
    company: dict,
) -> Output:
    bold = Font(bold=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Subunternehmer"
    ws["A1"] = f"{company['name']} – Einkaufspreise Subunternehmer (vertraulich)"
    ws["A1"].font = bold
    for k, title in enumerate(["ID", "Name", "PLZ-Bereiche (erste Ziffer)"]):
        ws.cell(3, k + 1, title).font = bold
    for i, s in enumerate(subs):
        ws.cell(4 + i, 1, s.sub_id)
        ws.cell(4 + i, 2, s.name)
        ws.cell(4 + i, 3, ", ".join(f"{a}xxxx" for a in s.areas))
    for label, start, end in price_versions(cfg):
        for s in subs:
            own = [ln for ln in lines if ln.sub_id == s.sub_id and ln.valid_from == start]
            ws = wb.create_sheet(f"{s.sub_id} Stückgut {label}")
            ws["A1"] = f"{s.name} – Stückgut-Einkaufspreise, {validity_text(start, end)}"
            ws["A1"].font = bold
            ws.cell(3, 1, "Gewicht (kg)").font = bold
            ws.cell(3, 2, "Einheit").font = bold
            for z in range(1, 9):
                ws.cell(3, 2 + z, f"Zone {z}").font = bold
            brackets = sorted({(ln.kg_from, ln.kg_to, ln.unit) for ln in own})
            for i, (kg_from, kg_to, unit) in enumerate(brackets):
                ws.cell(4 + i, 1, bracket_label(kg_from, kg_to))
                ws.cell(4 + i, 2, "EUR/Sendung" if unit == "PER_SHIPMENT" else "EUR/100 kg")
                for ln in own:
                    if ln.kg_from == kg_from:
                        ws.cell(4 + i, 2 + ln.zone, float(ln.cost)).number_format = "0.00"
    ws = wb.create_sheet("FTL Kosten")
    ws["A1"] = "Komplettladungen – Einkauf in EUR je km (alle Subunternehmer)"
    ws["A1"].font = bold
    for k, title in enumerate(["gültig ab", "gültig bis", "Fahrzeug", "Entfernung", "EUR je km"]):
        ws.cell(3, k + 1, title).font = bold
    for i, r in enumerate(ftl_costs):
        values = [
            r.valid_from.strftime("%d.%m.%Y"),
            (r.valid_to - timedelta(days=1)).strftime("%d.%m.%Y"),
            r.vehicle,
            km_label(r.km_from, r.km_to),
            float(r.cost_per_km),
        ]
        for k, v in enumerate(values):
            ws.cell(4 + i, k + 1, v)
    ws = wb.create_sheet("Nebenkosten")
    ws["A1"] = (
        "Nebenkosten der Subunternehmer (Diesel und Maut: gleiche Prozentsätze wie im Verkauf)"
    )
    ws["A1"].font = bold
    for k, title in enumerate(["Jahr", "Leistung", "Betrag", "Einheit"]):
        ws.cell(3, k + 1, title).font = bold
    for i, e in enumerate(extras):
        for k, v in enumerate(
            [e.valid_from.year, EXTRA_NAMES[e.code][0], float(e.value), e.unit_text]
        ):
            ws.cell(4 + i, k + 1, v)
    out = Output()
    out.add(FILE, xlsx_bytes(wb, fixed_datetime(cfg), company["name"]))
    return out
