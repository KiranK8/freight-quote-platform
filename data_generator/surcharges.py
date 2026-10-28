"""Surcharge catalogue, versions 2025, 2026 and 2027 (2027: Avis 16.00, rest unchanged).

Fixed amounts in 2025 are the 2026 amounts divided by 1.035 (Avis: 12.00 as given);
percentages and the insurance minimum are the same in both years. The catalogue has one
"Hebebühne" row; the ground truth splits it into pickup and delivery (one charge each).
"""

from __future__ import annotations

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
from data_generator.model import SurchargeRule

FILE = "surcharges/surcharge_catalogue.xlsx"

# config key -> (catalogue name, charge codes, calc_method, condition text)
CATALOGUE = {
    "TOLL": (
        "Mautzuschlag",
        ["TOLL"],
        "PCT_NET_FREIGHT",
        "alle Sendungen ohne abweichende Vereinbarung",
    ),
    "AVIS": ("Avisierung", ["AVIS"], "PER_SHIPMENT", "telefonische Anmeldung beim Empfänger"),
    "TAIL_LIFT": (
        "Hebebühne",
        ["TAIL_LIFT_PICKUP", "TAIL_LIFT_DELIVERY"],
        "PER_STOP",
        "je Abholung oder Zustellung mit Hebebühnenfahrzeug",
    ),
    "PALLET_EXCHANGE": (
        "Palettentausch",
        ["PALLET_EXCHANGE"],
        "PER_PALLET",
        "je getauschte Palette",
    ),
    "ADR": ("Gefahrgutzuschlag (ADR)", ["ADR"], "PER_100KG", "je 100 kg frachtpflichtiges Gewicht"),
    "EXPRESS": (
        "Expresszuschlag",
        ["EXPRESS"],
        "PCT_NET_FREIGHT",
        "Zustellung am nächsten Werktag",
    ),
    "FIXED_DAY": ("Fixtag", ["FIXED_DAY"], "PER_SHIPMENT", "Zustellung an einem festen Tag"),
    "FIXED_TIME": ("Fixzeit", ["FIXED_TIME"], "PER_SHIPMENT", "Zustellung zu einer festen Uhrzeit"),
    "ISLAND": ("Inselzuschlag", ["ISLAND"], "PER_SHIPMENT", "Zustellung oder Abholung auf Inseln"),
    "INSURANCE": (
        "Warenversicherung",
        ["INSURANCE"],
        "PCT_GOODS_VALUE",
        "auf Wunsch, vom Warenwert",
    ),
    "WAITING_TIME": (
        "Wartezeit",
        ["WAITING_TIME"],
        "PER_STARTED_HOUR",
        "je angefangene Stunde nach 30 freien Minuten",
    ),
}
FIXED_AMOUNT = {"PER_SHIPMENT", "PER_STOP", "PER_PALLET", "PER_100KG", "PER_STARTED_HOUR"}


def build_surcharges(cfg: dict[str, Any]) -> list[SurchargeRule]:
    rules = []
    increase = D(cfg["tariffs"]["increase_2026"])
    for label, start, end in price_versions(cfg):
        for key, spec in cfg["surcharges_2026"].items():
            name, codes, method, conditions = CATALOGUE[key]
            value = D(spec["value"])
            if label == "2027":
                value = D(cfg["year_2027"]["surcharge_values"].get(key, spec["value"]))
            if label == "2025":
                if "value_2025" in spec:
                    value = D(spec["value_2025"])
                elif method in FIXED_AMOUNT:
                    value = money(value / increase)
            for code in codes:
                rules.append(
                    SurchargeRule(
                        valid_from=start,
                        valid_to=end,
                        code=code,
                        name_de=name,
                        value=value,
                        unit_text=spec["unit"],
                        calc_method=method,
                        basis_text=spec.get("basis", ""),
                        conditions=conditions,
                        minimum=D(spec["minimum"]) if "minimum" in spec else None,
                        free_minutes=spec.get("free_minutes"),
                    )
                )
    return rules


def render_surcharges(cfg: dict[str, Any], rules: list[SurchargeRule], company: dict) -> Output:
    bold = Font(bold=True)
    wb = Workbook()
    wb.remove(wb.active)
    for label, start, end in price_versions(cfg):
        ws = wb.create_sheet(f"Zuschläge {label}")
        ws["A1"] = company["name"]
        ws["A2"] = f"Zuschlagsliste {label}, {validity_text(start, end)}"
        ws["A2"].font = bold
        for k, title in enumerate(
            [
                "Zuschlag",
                "Betrag",
                "Einheit",
                "Berechnungsgrundlage",
                "Bedingungen",
                "Mindestbetrag EUR",
            ]
        ):
            ws.cell(4, k + 1, title).font = bold
        seen = set()
        row = 5
        for r in rules:
            if r.valid_from != start or r.name_de in seen:
                continue
            seen.add(r.name_de)
            ws.cell(row, 1, r.name_de)
            ws.cell(row, 2, float(r.value)).number_format = "0.00"
            ws.cell(row, 3, r.unit_text)
            ws.cell(row, 4, r.basis_text)
            ws.cell(row, 5, r.conditions)
            if r.minimum is not None:
                ws.cell(row, 6, float(r.minimum)).number_format = "0.00"
            row += 1
        ws.cell(
            row + 1,
            1,
            "Alle Beträge in EUR netto zuzüglich Mehrwertsteuer. Prozentuale "
            "Zuschläge beziehen sich auf die angegebene Berechnungsgrundlage.",
        )
    out = Output()
    out.add(FILE, xlsx_bytes(wb, fixed_datetime(cfg), company["name"]))
    return out
