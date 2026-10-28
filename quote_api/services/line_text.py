"""Price line texts in the caller's language (contract 1.3).

The engine stores each line's text once, in English: the charge name (ref.charge_type
name_en) followed by details, e.g. "Base freight (zone 7, 2000-2500 kg)". The answer is
written in the language of the Accept-Language header (de or en, default de): English as
stored; German with name_de of ref.charge_type and the detail words translated below,
numbers in German style ("Diesel surcharge 9.5 %" -> "Dieselzuschlag 9,5 %", "2,001-2,500 kg"
-> "2.001–2.500 kg").
A text that does not start with the English charge name is returned unchanged.
"""

from __future__ import annotations

import re
from typing import Literal

import psycopg

Language = Literal["de", "en"]
DEFAULT: Language = "de"

# English detail words of pricing_engine (base, surcharges, toll, discount, diesel) in German
GERMAN = (
    (re.compile(r"(\d+)-open km"), r"ab \1 km"),
    (re.compile(r"\bfrom price history, median\b"), "aus Preishistorie, Median"),
    (re.compile(r"\bper shipment\b"), "je Sendung"),
    (re.compile(r"\bper (100 kg|km)\b"), r"je \1"),
    (re.compile(r"\bbreak weight\b"), "Knickgewicht"),
    (re.compile(r"\bpart load\b"), "Teilladung"),
    (re.compile(r"\bfull truck\b"), "Komplettladung"),
    (re.compile(r"\bminimum price\b"), "Mindestpreis"),
    (re.compile(r"\btoll share\b"), "Mautanteil"),
    (re.compile(r"\bzone\b"), "Zone"),
    (re.compile(r"\(contract\)"), "(Vertrag)"),
    (re.compile(r"\(top-up\)"), "(Auffüllung)"),
    (re.compile(r"\(minimum\b"), "(Mindestbetrag"),
    (re.compile(r"\(maximum\b"), "(Höchstbetrag"),
)
# numbers: English "2,001" / "9.5" -> German "2.001" / "9,5"; kg ranges with an en dash
NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+")
KG_RANGE = re.compile(r"(\d[\d.,]*)-(\d[\d.,]*) kg")


def _german_number(match: re.Match) -> str:
    return match.group(0).replace(",", "X").replace(".", ",").replace("X", ".")


def language(accept_language: str | None) -> Language:
    """The best of de/en from an Accept-Language header ("en-GB,en;q=0.9" -> en)."""
    best: tuple[float, Language] | None = None
    for part in (accept_language or "").split(","):
        tag, _, params = part.strip().partition(";")
        primary = tag.strip().lower().split("-")[0]
        if primary not in ("de", "en"):
            continue
        q = 1.0
        m = re.match(r"\s*q=([0-9.]+)\s*\Z", params)
        if m:
            try:
                q = float(m.group(1))
            except ValueError:
                continue
        if q > 0 and (best is None or q > best[0]):
            best = (q, primary)  # type: ignore[assignment]
    return best[1] if best else DEFAULT


def charge_names(conn: psycopg.Connection) -> dict[str, tuple[str, str]]:
    rows = conn.execute("SELECT charge_code, name_de, name_en FROM ref.charge_type").fetchall()
    return {code: (de, en) for code, de, en in rows}


def localize(
    description: str, charge_code: str, names: dict[str, tuple[str, str]], lang: Language
) -> str:
    if lang == "en" or charge_code not in names:
        return description
    name_de, name_en = names[charge_code]
    if not description.startswith(name_en):
        return description
    detail = description[len(name_en) :]
    for pattern, german in GERMAN:
        detail = pattern.sub(german, detail)
    detail = NUMBER.sub(_german_number, detail)
    detail = KG_RANGE.sub(lambda m: f"{m.group(1)}–{m.group(2)} kg", detail)
    return name_de + detail


def localize_lines(conn: psycopg.Connection, lines: list[dict], lang: Language) -> list[dict]:
    """Line dicts (answer JSON) with the description in the given language."""
    if lang == "en" or not lines:
        return lines
    names = charge_names(conn)
    return [
        {**line, "description": localize(line["description"], line["charge_code"], names, lang)}
        for line in lines
    ]
