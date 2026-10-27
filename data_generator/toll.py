"""Road toll rates 2026 as a text-based PDF, shaped like a public rate table.

Values are synthetic: the anchor is 34.8 ct/km for vehicles over 18 t with 5 or more axles,
CO2 class 1, Euro VI; the other cells are derived with fixed factors. The footer says the
table is synthetic. The pricing uses toll percentages, so this table is for information
and for later checks of the toll method (open question).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

from data_generator.common import D, Output, de_number, pdf_bytes, round_to

FILE = "toll/toll_rates_2026.pdf"

WEIGHT_CLASSES = [
    ("7,5 t bis unter 12 t", "alle", "0.50"),
    ("12 t bis 18 t", "alle", "0.72"),
    ("über 18 t", "bis 3", "0.79"),
    ("über 18 t", "4", "0.92"),
    ("über 18 t", "5 und mehr", "1.00"),
]
CO2_FACTORS = {1: "1.00", 2: "0.94", 3: "0.86", 4: "0.55", 5: "0.20"}


def build_toll(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    anchor = D(cfg["toll"]["anchor_ct_per_km"])
    rows = []
    for weight, axles, wf in WEIGHT_CLASSES:
        for co2, cf in CO2_FACTORS.items():
            rows.append(
                {
                    "valid_from": "2026-01-01",
                    "valid_to": "2027-01-01",
                    "weight_class": weight,
                    "axles": axles,
                    "emission_class": "Euro VI",
                    "co2_class": co2,
                    "ct_per_km": round_to(anchor * D(wf) * D(cf), 1),
                }
            )
    return rows


def render_toll(rows: list[dict[str, Any]], company: dict) -> Output:
    styles = getSampleStyleSheet()
    table: list[list[str]] = [
        ["Gewichtsklasse", "Achsen", "Schadstoffklasse"] + [f"CO2-Klasse {c}" for c in CO2_FACTORS]
    ]
    for weight, axles, _ in WEIGHT_CLASSES:
        cells = [r for r in rows if r["weight_class"] == weight and r["axles"] == axles]
        table.append([weight, axles, "Euro VI"] + [de_number(r["ct_per_km"], 1) for r in cells])
    grid = Table(table, repeatRows=1)
    grid.setStyle(
        TableStyle(
            [("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.4, (0.5, 0.5, 0.5))]
        )
    )
    flow = [
        Paragraph("Mautsätze 2026 für Lkw auf Bundesautobahnen und Bundesstraßen", styles["Title"]),
        Paragraph(
            "Gültig ab 01.01.2026. Mautsatz in Cent je Kilometer (ct/km), Summe aus "
            "Infrastruktur, Luftverschmutzung, Lärm und CO2-Anteil.",
            styles["Normal"],
        ),
        Spacer(1, 10),
        grid,
        Spacer(1, 14),
        Paragraph(
            f"Zusammengestellt von {company['name']} für die interne Kalkulation.", styles["Normal"]
        ),
        Paragraph(
            "Synthetische Beispieltabelle für Test- und Schulungszwecke – keine amtlichen Werte.",
            styles["Italic"],
        ),
    ]
    out = Output()
    out.add(FILE, pdf_bytes(flow, company["name"], "Mautsätze 2026"))
    return out


def anchor_rate(rows: list[dict[str, Any]]) -> Decimal:
    return [r["ct_per_km"] for r in rows if r["axles"] == "5 und mehr" and r["co2_class"] == 1][0]
