"""Diesel: monthly price index (25 months) and the floater bands.

The index moves randomly within the configured range; October 2026 is fixed at 1.62
EUR/l (the month before the example pickup). Floater bands are 0.05 EUR wide from 1.30,
start included, end excluded, +0.75 percentage points per band, 1.60-1.65 = 11.5 %.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from data_generator.common import D, Output, csv_bytes, de_number, np_rng, round_to
from data_generator.model import FloaterBand

INDEX_FILE = "diesel/diesel_index_monthly.csv"
BANDS_FILE = "diesel/diesel_floater_bands.csv"


def _months(start: str, end: str) -> list[date]:
    y, m = (int(x) for x in str(start).split("-"))
    ye, me = (int(x) for x in str(end).split("-"))
    months = []
    while (y, m) <= (ye, me):
        months.append(date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def build_diesel(cfg: dict[str, Any]) -> tuple[dict[date, Decimal], list[FloaterBand]]:
    d = cfg["diesel"]
    rng = np_rng(cfg["seed"], "diesel")
    low, high = (D(x) for x in d["price_range"])
    fixed = {k: D(v) for k, v in d["fixed_months"].items()}
    price = (low + high) / 2
    index = {}
    for month in _months(d["months"]["from"], d["months"]["to"]):
        step = D(round(float(rng.normal(0, 0.035)), 3))
        price = min(max(price + step, low), high)
        key = month.strftime("%Y-%m")
        if key in fixed:
            price = fixed[key]
        index[month] = round_to(price, 3)

    b = d["bands"]
    width, start, end = D(b["width"]), D(b["start"]), D(b["end"])
    bands = []
    p = start
    while p < end:
        steps = (p - D(b["anchor_from"])) / width
        bands.append(FloaterBand(p, p + width, D(b["anchor_pct"]) + steps * D(b["step_pct"])))
        p += width
    return index, [FloaterBand(x.price_from, x.price_to, round_to(x.pct, 2)) for x in bands]


def render_diesel(index: dict[date, Decimal], bands: list[FloaterBand]) -> Output:
    out = Output()
    rows = [
        [
            m.strftime("%Y-%m"),
            de_number(v, 3),
            "EUR/l",
            "synthetisch: Monatsdurchschnitt Dieselpreis an öffentlichen Tankstellen",
        ]
        for m, v in sorted(index.items())
    ]
    out.add(INDEX_FILE, csv_bytes(["Monat", "Preis", "Einheit", "Quelle"], rows))
    rows = [[de_number(b.price_from), de_number(b.price_to), de_number(b.pct)] for b in bands]
    out.add(
        BANDS_FILE,
        csv_bytes(["Dieselpreis_von_EUR", "Dieselpreis_bis_unter_EUR", "Zuschlag_Prozent"], rows),
    )
    return out
