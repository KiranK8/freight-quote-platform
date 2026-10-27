"""Toll table extractor (PDF): one row per weight class and CO2 class.

The table is the first table of the document whose header row has the columns
"Gewichtsklasse", "Achsen", "Schadstoffklasse" and "CO2-Klasse n". The title is the
first text line, the validity the line with "Gültig ab".
"""

from __future__ import annotations

import re

from ingestion.extractors.base import Block, Located

NAME = "toll"
VERSION = "1"
TABLES = ("extracted_toll_rate",)


def extract(blocks: list[Block]) -> dict[str, list[Located]]:
    out: dict[str, list[Located]] = {"extracted_toll_rate": []}
    lines = [b for b in blocks if b.block_type in {"LINE", "PARAGRAPH", "HEADING"}]
    title = lines[0] if lines else None
    validity = next((b for b in lines if re.search(r"g[üu]ltig ab", b.text, re.I)), None)
    cells = [b for b in blocks if b.block_type == "TABLE_CELL"]
    for table_no in sorted({c.table_no for c in cells}):
        grid = {(c.table_row, c.table_col): c for c in cells if c.table_no == table_no}
        header = {col: c.text.strip() for (row, col), c in grid.items() if row == 1}
        names = {text.lower(): col for col, text in header.items()}
        if not {"gewichtsklasse", "achsen", "schadstoffklasse"} <= set(names):
            continue
        co2_cols = [col for col, text in header.items() if text.lower().startswith("co2-klasse")]
        rows = sorted({row for (row, _) in grid if row > 1})
        for row in rows:
            weight = grid.get((row, names["gewichtsklasse"]))
            axles = grid.get((row, names["achsen"]))
            emission = grid.get((row, names["schadstoffklasse"]))
            for col in sorted(co2_cols):
                value = grid.get((row, col))
                if value is None or weight is None:
                    continue
                refs = {
                    "ct_per_km": f"table {table_no} row {row} col {col}",
                    "weight_class": f"table {table_no} row {row} col {names['gewichtsklasse']}",
                }
                if validity:
                    refs["validity"] = f"block {validity.block_no}"
                out["extracted_toll_rate"].append(
                    Located(
                        values={
                            "title_text": title.text.strip() if title else None,
                            "validity_text": validity.text.strip() if validity else None,
                            "weight_class_text": weight.text.strip(),
                            "axles_text": axles.text.strip() if axles else "",
                            "emission_class_text": emission.text.strip() if emission else "",
                            "co2_class_text": header[col],
                            "ct_per_km_text": value.text.strip(),
                        },
                        source_ref=f"table {table_no} row {row} col {col}",
                        sheet=f"page {value.page}",
                        refs=refs,
                        confidence=1.0 if validity else 0.7,
                    )
                )
        break
    return out
