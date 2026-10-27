"""Rates extractor: full truck load (FTL) and part load sheets of the rates workbook.

FTL sheets: a header row with "Fahrzeug", distance band labels and "Mindestpreis";
one row per vehicle. Part load sheets: a header row with "Entfernung" and
"EUR je Lademeter"; one row per distance band. The validity is the sheet text with
"gültig".
"""

from __future__ import annotations

from ingestion.extractors.base import VALIDITY_RE, Located, Sheet

NAME = "rates"
VERSION = "1"
TABLES = ("extracted_ftl_rate", "extracted_part_load_rate")


def _validity(sheet: Sheet) -> tuple[str | None, str | None]:
    cells = sheet.find(VALIDITY_RE)
    return (cells[0].text.strip(), cells[0].ref) if cells else (None, None)


def extract(sheets: dict[str, Sheet]) -> dict[str, list[Located]]:
    out: dict[str, list[Located]] = {t: [] for t in TABLES}
    for sheet in sheets.values():
        validity, validity_ref = _validity(sheet)
        header = sheet.header_row("Fahrzeug")
        if header is not None:
            min_col = sheet.column_starting(header, "Mindestpreis")
            bands = [c for c in sheet.row(header) if "km" in c.text and c.col != min_col]
            r = header + 1
            while sheet.text(r, 1):
                vehicle = sheet.get(r, 1)
                minimum = sheet.get(r, min_col) if min_col else None
                for band in bands:
                    price = sheet.get(r, band.col)
                    if price is None:
                        continue
                    refs = {"price": price.ref, "vehicle": vehicle.ref, "km_band": band.ref}
                    if minimum:
                        refs["min_price"] = minimum.ref
                    if validity_ref:
                        refs["validity"] = validity_ref
                    out["extracted_ftl_rate"].append(
                        Located(
                            values={
                                "validity_text": validity,
                                "vehicle_text": vehicle.text.strip(),
                                "km_band_text": band.text.strip(),
                                "price_text": price.text,
                                "min_price_text": minimum.text if minimum else None,
                            },
                            source_ref=price.ref,
                            sheet=sheet.name,
                            refs=refs,
                            confidence=1.0 if validity else 0.7,
                        )
                    )
                r += 1
        header = sheet.header_row("Entfernung")
        if header is not None:
            price_col = sheet.column_starting(header, "EUR je Lademeter")
            band_col = sheet.column_of(header, "Entfernung")
            r = header + 1
            while price_col and sheet.text(r, band_col):
                band, price = sheet.get(r, band_col), sheet.get(r, price_col)
                if price is not None:
                    refs = {"price": price.ref, "km_band": band.ref}
                    if validity_ref:
                        refs["validity"] = validity_ref
                    out["extracted_part_load_rate"].append(
                        Located(
                            values={
                                "validity_text": validity,
                                "km_band_text": band.text.strip(),
                                "price_text": price.text,
                            },
                            source_ref=price.ref,
                            sheet=sheet.name,
                            refs=refs,
                            confidence=1.0 if validity else 0.7,
                        )
                    )
                r += 1
    return out
