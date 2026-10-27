"""Readers for the generated files, used by the synthetic data tests."""

import csv
import io
from datetime import date
from decimal import Decimal

from data_generator.shipments import OLD_COLUMNS


def read_csv(data: bytes, encoding: str = "utf-8", sep: str = ";") -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(data.decode(encoding)), delimiter=sep))


def read_fixed_width(data: bytes) -> list[dict[str, str]]:
    """Old shipment files: columns of OLD_COLUMNS separated by one space."""
    lines = data.decode("cp1252").splitlines()
    rows = []
    for line in lines[1:]:
        row, pos = {}, 0
        for name, width, _ in OLD_COLUMNS:
            row[name] = line[pos : pos + width].strip()
            pos += width + 1
        rows.append(row)
    return rows


def de_decimal(text: str) -> Decimal:
    """German number text (1.234,56) -> Decimal."""
    return Decimal(text.replace(".", "").replace(",", "."))


def parse_date(text: str) -> date | None:
    if len(text) == 8 and text.isdigit():
        return date(int(text[:4]), int(text[4:6]), int(text[6:]))
    if len(text) == 10 and text[2] == "." and text[5] == ".":
        return date(int(text[6:]), int(text[3:5]), int(text[:2]))
    return None
