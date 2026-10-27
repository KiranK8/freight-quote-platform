"""Contract term extractor: rule-based text patterns on the contract text.

The paragraphs (Word) or lines (PDF) are joined into one text; every pattern below is
searched in it. A hit becomes one extracted_contract_term row with the values as
written, the sentence it was found in (evidence), the pattern name and a confidence.
Patterns for unusual wording have a confidence below 0.9, which sends the contract to
review in silver (e.g. a validity given only as "für das Jahr 2026", or a discount
found only in a table). Nothing is converted here: "8 v.H." stays "8".
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ingestion.extractors.base import Block, Located

NAME = "contract"
VERSION = "1"
TABLES = ("extracted_contract_term",)

NUM = r"(\d+(?:,\d+)?)"
DATE = r"(\d{1,2}\.\d{1,2}\.\d{2,4})"
LONG_DATE = r"(\d{1,2}\.\s*[A-Za-zäöüÄÖÜ]+\s+\d{4})"


@dataclass(frozen=True)
class Pattern:
    pattern_id: str
    term: str
    regex: re.Pattern
    confidence: float
    detail: str | None = None  # fixed detail value (mode) when the pattern implies it


def _p(pattern_id, term, regex, confidence, detail=None) -> Pattern:
    return Pattern(pattern_id, term, re.compile(regex, re.I), confidence, detail)


PATTERNS = [
    _p("CONTRACT_ID", "CONTRACT_ID", r"Vertragsnummer:\s*(RV-\d{4}-\d{3,6})", 1.0),
    # customer party: "<name>, <street>, <plz> <city>, Kundennummer <no>"
    _p(
        "CUSTOMER_PARTY",
        "CUSTOMER",
        r"(?P<name>[^\n,]+?),\s*(?P<street>[^,\n]+?),\s*(?P<plz>\d{4,5})\s+(?P<city>[^,\n]+?),"
        r"\s*Kundennummer\s*(?P<no>\d+)",
        1.0,
    ),
    _p("VALIDITY_FROM_TO", "VALIDITY", rf"gilt\s+vom\s+{DATE}\s+bis\s+{DATE}", 1.0),
    _p("VALIDITY_TERM", "VALIDITY", rf"Laufzeit:\s*{DATE}\s*[–-]\s*{DATE}", 1.0),
    _p(
        "VALIDITY_IN_FORCE",
        "VALIDITY",
        rf"tritt\s+am\s+{LONG_DATE}\s+in\s+Kraft\s+und\s+endet\s+am\s+{LONG_DATE}",
        1.0,
    ),
    _p("VALIDITY_YEAR_ONLY", "VALIDITY", r"für\s+das\s+Jahr\s+(\d{4})", 0.80, "YEAR_ONLY"),
    _p("PRICE_BASIS_CUSTOMER", "PRICE_BASIS", r"(Kundentarif\s+KT-\d{3,6})", 1.0),
    _p("PRICE_BASIS_GROUP", "PRICE_BASIS", r"(Verbandstarif[^.(]*\((GRP-[A-Z_]+)\))", 1.0),
    _p("PRICE_BASIS_STANDARD_YEAR", "PRICE_BASIS", r"(Haustarif\s+\d{4})", 1.0),
    _p(
        "PRICE_BASIS_STANDARD_CURRENT",
        "PRICE_BASIS",
        r"(Haustarif\s+in\s+der\s+jeweils\s+gültigen\s+Fassung)",
        0.95,
    ),
    _p("DISCOUNT_RABATT_VON", "DISCOUNT", rf"Rabatt\s+von\s+{NUM}\s*%", 1.0),
    _p("DISCOUNT_NACHLASS", "DISCOUNT", rf"Nachlass\s+von\s+{NUM}\s*Prozent", 1.0),
    _p("DISCOUNT_VH", "DISCOUNT", rf"{NUM}\s*v\.\s?H\.\s*Rabatt", 0.95),
    _p("DISCOUNT_RABATT_PCT", "DISCOUNT", rf"Rabatt\s+{NUM}\s*%\s+auf", 1.0),
    _p("DISCOUNT_NONE", "DISCOUNT", r"(kein(?:en)?)\s+Rabatt", 1.0, "NONE"),
    _p("DIESEL_FIXED", "DIESEL", rf"pauschaler\s+Dieselzuschlag\s+von\s+{NUM}\s*%", 1.0, "FIXED"),
    _p("DIESEL_FLOATER", "DIESEL", r"(Dieselfloater)", 1.0, "FLOATER"),
    _p(
        "TOLL_INCLUDED",
        "TOLL",
        r"Maut\s+ist\s+in\s+den\s+vereinbarten\s+Frachtpreisen\s+(enthalten)",
        1.0,
        "INCLUDED",
    ),
    _p(
        "TOLL_PER_KM",
        "TOLL",
        rf"Maut\s+wird\s+mit\s+{NUM}\s*EUR\s+je\s+Lastkilometer",
        1.0,
        "PER_KM",
    ),
    _p(
        "TOLL_PERCENT",
        "TOLL",
        rf"Maut\s+wird\s+mit\s+{NUM}\s*%\s+der\s+Nettofracht",
        1.0,
        "PERCENT",
    ),
    _p("PAYMENT_DAYS", "PAYMENT_TERMS", r"innerhalb\s+von\s+(\d+)\s+Tagen", 1.0),
]
# A discount table: a row whose first cell names the service and another cell has "<n> %".
TABLE_DISCOUNT_CONFIDENCE = 0.85


def _text_with_offsets(blocks: list[Block]) -> tuple[str, list[tuple[int, int, Block]]]:
    parts, spans, pos = [], [], 0
    for b in blocks:
        parts.append(b.text)
        spans.append((pos, pos + len(b.text), b))
        pos += len(b.text) + 1
    return "\n".join(parts), spans


def _blocks_between(spans, start: int, end: int) -> list[Block]:
    return [b for s, e, b in spans if s < end and e > start] or [spans[-1][2]]


def extract(blocks: list[Block]) -> dict[str, list[Located]]:
    out: dict[str, list[Located]] = {"extracted_contract_term": []}
    text_blocks = [b for b in blocks if b.block_type != "TABLE_CELL" and b.text.strip()]
    text, spans = _text_with_offsets(text_blocks)
    for pattern in PATTERNS:
        for m in pattern.regex.finditer(text):
            hit = _blocks_between(spans, m.start(), m.end())
            groups = m.groupdict()
            if pattern.term == "CUSTOMER":
                values = {
                    "value_text": groups["no"],
                    "value2_text": groups["name"].strip(),
                    "detail_text": f"{groups['street'].strip()}|{groups['plz']}|"
                    f"{groups['city'].strip()}",
                }
            elif pattern.term == "VALIDITY" and m.lastindex and m.lastindex >= 2:
                values = {
                    "value_text": m.group(1),
                    "value2_text": m.group(2),
                    "detail_text": pattern.detail,
                }
            elif pattern.term == "PRICE_BASIS":
                values = {
                    "value_text": " ".join(m.group(1).split()),
                    "value2_text": None,
                    "detail_text": None,
                }
            else:
                values = {
                    "value_text": m.group(1) if m.lastindex else None,
                    "value2_text": None,
                    "detail_text": pattern.detail,
                }
            evidence = " ".join(" ".join(b.text.split()) for b in hit)
            out["extracted_contract_term"].append(
                Located(
                    values={
                        "term": pattern.term,
                        **values,
                        "evidence_text": evidence,
                        "pattern_id": pattern.pattern_id,
                        "block_no": hit[0].block_no,
                    },
                    source_ref=f"block {hit[0].block_no}",
                    sheet=f"page {hit[0].page}",
                    refs={"value": f"block {hit[0].block_no}"},
                    confidence=pattern.confidence,
                )
            )

    cells = [b for b in blocks if b.block_type == "TABLE_CELL"]
    for table_no in sorted({c.table_no for c in cells}):
        rows: dict[int, list[Block]] = {}
        for c in cells:
            if c.table_no == table_no:
                rows.setdefault(c.table_row, []).append(c)
        header = " ".join(c.text for c in rows.get(1, [])).lower()
        if "rabatt" not in header:
            continue
        for row_no, row in sorted(rows.items()):
            if row_no == 1:
                continue
            row.sort(key=lambda c: c.table_col)
            for c in row[1:]:
                m = re.search(rf"^{NUM}\s*%$", c.text.strip())
                if m:
                    evidence = " | ".join(x.text for x in row)
                    out["extracted_contract_term"].append(
                        Located(
                            values={
                                "term": "DISCOUNT",
                                "value_text": m.group(1),
                                "value2_text": row[0].text.strip(),
                                "detail_text": "TABLE",
                                "evidence_text": evidence,
                                "pattern_id": "DISCOUNT_TABLE",
                                "block_no": c.block_no,
                            },
                            source_ref=f"block {c.block_no} table {table_no} row {row_no}",
                            sheet=f"page {c.page}",
                            refs={
                                "value": f"table {table_no} row {row_no} col {c.table_col}",
                                "label": f"table {table_no} row {row_no} col 1",
                            },
                            confidence=TABLE_DISCOUNT_CONFIDENCE,
                        )
                    )
    return out
