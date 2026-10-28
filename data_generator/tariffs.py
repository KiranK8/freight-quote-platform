"""Groupage price lists: the standard list (2025, 2026, 2027), 5 customer lists, 1 group list.

Prices per 100 kg fall with the weight and rise with the zone. Up to 100 kg the price is
per shipment. The standard 2026 price for zone 7, 2001-2500 kg is the anchor (15.80);
2025 prices are the 2026 prices divided by 1.035. Customer lists are 5-15 % below the
standard and each uses a different layout. Planted: a bracket gap, overlapping validity
and a price "auf Anfrage".
2027 (phase 8, yearly price update): standard list x 1.03, each customer and the group list
x 1.02-1.04 (own random stream "tariffs-2027"), each as an extra sheet of its workbook.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font

from data_generator.common import (
    D,
    Output,
    Planted,
    de_date,
    de_number,
    fixed_datetime,
    money,
    price_versions,
    py_rng,
    validity_text,
    version_year,
    xlsx_bytes,
)
from data_generator.model import Contract, Tariff, TariffLine

STANDARD_FILE = "tariffs/standard_groupage.xlsx"
GROUP_FILE = "tariffs/group_retail_partners.xlsx"
Y2025, Y2026, Y2027 = date(2025, 1, 1), date(2026, 1, 1), date(2027, 1, 1)
ZONES = range(1, 9)
ANCHOR_ZONE = 7
ON_REQUEST = (8, 2500, 3000)  # zone, kg_from, kg_to shown "auf Anfrage" in layout L4
GAP_BRACKET = (1500, 2000)  # shown as 1501-1999 in layout L4


def standard_lines(cfg: dict[str, Any]) -> list[TariffLine]:
    t = cfg["tariffs"]
    zf = [D(f) for f in t["zone_factors"]]
    per_100 = D(t["anchor_price_2026"]) / zf[ANCHOR_ZONE - 1]
    lines = []
    for b in t["brackets"]:
        for z in ZONES:
            if b["unit"] == "PER_SHIPMENT":
                price = money(D(b["zone1_price"]) * zf[z - 1])
            else:
                price = money(per_100 * zf[z - 1] * D(b["factor"]))
            lines.append(TariffLine(z, b["from"], b["to"], b["unit"], price))
    return lines


def scaled(
    lines: list[TariffLine], factor: Decimal, divide: bool = False
) -> tuple[TariffLine, ...]:
    return tuple(
        TariffLine(
            ln.zone,
            ln.kg_from,
            ln.kg_to,
            ln.unit,
            money(ln.price / factor if divide else ln.price * factor),
        )
        for ln in lines
    )


def layout_of(tariff_customers: list[str]) -> dict[str, str]:
    """L1-L5 by customer number; L5 (two tables) is the customer whose list has two versions."""
    return {no: f"L{i + 1}" for i, no in enumerate(tariff_customers)}


def build_tariffs(cfg: dict[str, Any], contracts: list[Contract]) -> list[Tariff]:
    t = cfg["tariffs"]
    rng = py_rng(cfg["seed"], "tariffs")
    minimum = D(t["minimum_charge"])
    increase = D(t["increase_2026"])
    std26 = standard_lines(cfg)
    std25 = scaled(std26, increase, divide=True)
    (_, from25, to25), (_, from26, to26) = price_versions(cfg)[:2]
    tariffs = [
        Tariff(
            "STD-2025",
            "STANDARD",
            "",
            "STD",
            "Haustarif Stückgut 2025",
            from25,
            to25,
            minimum,
            std25,
            STANDARD_FILE,
        ),
        Tariff(
            "STD-2026",
            "STANDARD",
            "",
            "STD",
            "Haustarif Stückgut 2026",
            from26,
            to26,
            minimum,
            tuple(std26),
            STANDARD_FILE,
        ),
    ]
    kt_customers = sorted({c.customer_no for c in contracts if c.price_basis == "CUSTOMER"})
    layouts = layout_of(kt_customers)
    low, high = D(t["customer_factor"]["min"]), D(t["customer_factor"]["max"])
    steps = int((high - low) * 100)
    for no in kt_customers:
        factor = low + Decimal(rng.randint(0, steps)) / 100
        file = f"tariffs/customer_{no}.xlsx"
        lines26 = list(scaled(std26, factor))
        if layouts[no] == "L4":
            lines26 = [
                TariffLine(ln.zone, ln.kg_from, ln.kg_to, ln.unit, None)
                if (ln.zone, ln.kg_from, ln.kg_to) == ON_REQUEST
                else ln
                for ln in lines26
            ]
        name = f"Kundentarif KT-{no}"
        if layouts[no] == "L5":
            tariffs.append(
                Tariff(
                    f"KT-{no}-2025",
                    "CUSTOMER",
                    no,
                    f"KT-{no}",
                    name,
                    from25,
                    to25,
                    money(minimum * factor),
                    scaled(list(std25), factor),
                    file,
                )
            )
        tariffs.append(
            Tariff(
                f"KT-{no}-2026",
                "CUSTOMER",
                no,
                f"KT-{no}",
                name,
                from26,
                to26,
                money(minimum * factor),
                tuple(lines26),
                file,
            )
        )
    group = Tariff(
        "GRP-RETAIL_PARTNERS-2025",
        "GROUP",
        "RETAIL_PARTNERS",
        "GRP-RETAIL_PARTNERS",
        "Verbandstarif Handelspartner",
        Y2025,
        Y2027,
        minimum,
        scaled(std26, D(t["group_factor"])),
        GROUP_FILE,
    )
    tariffs.append(group)
    tariffs += tariffs_2027(cfg, tariffs, std26, kt_customers)
    return tariffs


def tariffs_2027(
    cfg: dict[str, Any], tariffs: list[Tariff], std26: list[TariffLine], kt_customers: list[str]
) -> list[Tariff]:
    """2027 versions derived from the versions valid on 31.12.2026."""
    versions = [v for v in price_versions(cfg) if v[0] == "2027"]
    if not versions:
        return []
    _, start, end = versions[0]
    y = cfg["year_2027"]
    rng = py_rng(cfg["seed"], "tariffs-2027")
    low, high = D(y["list_increase"]["min"]), D(y["list_increase"]["max"])
    step = D(y["list_increase"]["step"])
    choices = [low + step * k for k in range(int((high - low) / step) + 1)]
    last_day = date(start.year - 1, 12, 31)
    out = [
        Tariff(
            "STD-2027",
            "STANDARD",
            "",
            "STD",
            "Haustarif Stückgut 2027",
            start,
            end,
            D(cfg["tariffs"]["minimum_charge"]),
            scaled(std26, D(y["standard_increase"])),
            STANDARD_FILE,
        )
    ]
    for no in [*kt_customers, "RETAIL_PARTNERS"]:
        current = [
            x for x in tariffs if x.owner_ref == no and x.valid_from <= last_day < x.valid_to
        ][0]
        factor = rng.choice(choices)
        # cells "auf Anfrage" in 2026 get a price in 2027 (from the standard list ratio)
        base = [
            ln
            if ln.price is not None
            else TariffLine(
                ln.zone,
                ln.kg_from,
                ln.kg_to,
                ln.unit,
                next(s.price for s in std26 if (s.zone, s.kg_from) == (ln.zone, ln.kg_from)),
            )
            for ln in current.lines
        ]
        tid = current.tariff_ref + "-2027"
        out.append(
            Tariff(
                tid,
                current.owner,
                current.owner_ref,
                current.tariff_ref,
                current.name,
                start,
                end,
                current.minimum_charge,
                scaled(base, factor),
                current.file,
            )
        )
    return out


# --- rendering -----------------------------------------------------------------------------------


def bracket_label(kg_from: int, kg_to: int, thousands: bool = False, unit: str = "") -> str:
    def n(v: int) -> str:
        return f"{v:,}".replace(",", ".") if thousands else str(v)

    return f"{n(kg_from + 1)}-{n(kg_to)}{unit}"


def brackets(tariff: Tariff) -> list[tuple[int, int, str]]:
    return sorted({(ln.kg_from, ln.kg_to, ln.unit) for ln in tariff.lines})


def price_of(tariff: Tariff, zone: int, kg_from: int) -> Decimal | None:
    for ln in tariff.lines:
        if ln.zone == zone and ln.kg_from == kg_from:
            return ln.price
    raise LookupError


def _header_block(ws, company: dict, title: str, validity: str, bold: Font) -> None:
    addr = company["address"]
    ws["A1"] = company["name"]
    ws["A1"].font = bold
    ws["A2"] = f"{addr['street']}, {addr['postal_code']} {addr['city']}"
    ws["A4"] = title
    ws["A4"].font = bold
    ws["A5"] = validity
    ws["A6"] = "Preise in EUR netto zuzüglich Mehrwertsteuer"


def _footnotes(ws, row: int, minimum: Decimal) -> None:
    notes = [
        "1) Sendungen bis 100 kg: Preis je Sendung (Spalte Einheit).",
        "2) Ab 101 kg: Preis je 100 kg; das frachtpflichtige Gewicht wird auf volle 100 kg "
        "aufgerundet.",
        f"3) Mindestfracht je Sendung: {de_number(minimum)} EUR.",
        "4) Frachtpflichtiges Gewicht: höchster Wert aus Ist-Gewicht, Volumengewicht "
        "(1 m³ = 250 kg) und Lademetergewicht (1 Lademeter = 1.500 kg).",
        "5) Dieselzuschlag, Maut und Nebenleistungen gemäß Zuschlagsliste.",
    ]
    for i, text in enumerate(notes):
        ws.cell(row + i, 1, text)


def _standard_sheet(ws, tariff: Tariff, company: dict, bold: Font, validity: str) -> None:
    _header_block(ws, company, tariff.name, validity, bold)
    ws.cell(8, 1, "Gewicht (kg)").font = bold
    ws.cell(8, 2, "Einheit").font = bold
    for z in ZONES:
        ws.cell(8, 2 + z, f"Zone {z}").font = bold
    row = 9
    for kg_from, kg_to, unit in brackets(tariff):
        ws.cell(row, 1, bracket_label(kg_from, kg_to))
        ws.cell(row, 2, "EUR/Sendung" if unit == "PER_SHIPMENT" else "EUR/100 kg")
        for z in ZONES:
            cell = ws.cell(row, 2 + z, float(price_of(tariff, z, kg_from)))
            cell.number_format = "#,##0.00"
        row += 1
    _footnotes(ws, row + 1, tariff.minimum_charge)


def _validity_text(t: Tariff) -> str:
    return validity_text(t.valid_from, t.valid_to)


def render_standard(cfg, tariffs: list[Tariff], zone_map_rows: list[dict], company: dict) -> bytes:
    bold = Font(bold=True)
    wb = Workbook()
    wb.remove(wb.active)
    for t in [t for t in tariffs if t.owner == "STANDARD"]:
        ws = wb.create_sheet(f"Tarif {version_year(t.valid_to)}")
        _standard_sheet(ws, t, company, bold, _validity_text(t))
    ws = wb.create_sheet("Zonen")
    ws["A1"] = "Zonenzuordnung ab Depot Hamburg (PLZ-Bereich = erste zwei Stellen)"
    ws["A1"].font = bold
    for k, title in enumerate(["PLZ von", "PLZ bis", "Zone", "km ab Depot", "Hauptort"]):
        ws.cell(3, k + 1, title).font = bold
    for i, r in enumerate(zone_map_rows):
        values = [
            r["plz2_from"],
            r["plz2_to"],
            int(r["zone"]),
            int(r["km_from_depot"]),
            r["main_city"],
        ]
        for k, v in enumerate(values):
            ws.cell(4 + i, k + 1, v)
    return xlsx_bytes(wb, fixed_datetime(cfg), company["name"])


def render_group(cfg, tariffs: list[Tariff], company: dict) -> bytes:
    bold = Font(bold=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Verbandstarif"
    groups = sorted((t for t in tariffs if t.owner == "GROUP"), key=lambda t: t.valid_from)
    t = groups[0]
    _standard_sheet(ws, t, company, bold, _validity_text(t))
    ws["A3"] = "Für Mitglieder der Einkaufsgruppe Handelspartner (Kundengruppe RETAIL_PARTNERS)"
    for later in groups[1:]:  # yearly versions as extra sheets (2027, phase 8)
        ws = wb.create_sheet(f"Verbandstarif {version_year(later.valid_to)}")
        _standard_sheet(ws, later, company, bold, _validity_text(later))
        ws["A3"] = "Für Mitglieder der Einkaufsgruppe Handelspartner (Kundengruppe RETAIL_PARTNERS)"
    return xlsx_bytes(wb, fixed_datetime(cfg), company["name"])


def render_customer(
    cfg,
    no: str,
    layout: str,
    versions: list[Tariff],
    company: dict,
    customer_name: str,
    out: Output,
    later: list[Tariff] | None = None,
) -> bytes:
    """One customer price list in its own layout (L1-L5); later versions (2027) are extra
    sheets in the standard layout."""
    bold = Font(bold=True)
    wb = Workbook()
    ws = wb.active
    ws.title = f"KT-{no}"
    t = versions[-1]
    file = t.file
    _header_block(ws, company, f"{t.name} für {customer_name}", _validity_text(t), bold)
    rows = brackets(t)

    if layout == "L1":  # zones as rows, brackets as columns
        ws.cell(8, 1, "Zone").font = bold
        for k, (kg_from, kg_to, _) in enumerate(rows):
            ws.cell(8, 2 + k, f"{bracket_label(kg_from, kg_to)} kg").font = bold
        for z in ZONES:
            ws.cell(8 + z, 1, z)
            for k, (kg_from, _, _) in enumerate(rows):
                ws.cell(8 + z, 2 + k, float(price_of(t, z, kg_from))).number_format = "0.00"
        _footnotes(ws, 18, t.minimum_charge)
    elif layout == "L2":  # "2.001-2.500 kg" labels, prices as German text
        ws.cell(8, 1, "Gewichtsstufe").font = bold
        for z in ZONES:
            ws.cell(8, 1 + z, f"Zone {z}").font = bold
        for i, (kg_from, kg_to, unit) in enumerate(rows):
            suffix = " kg (je Sendung)" if unit == "PER_SHIPMENT" else " kg"
            ws.cell(9 + i, 1, bracket_label(kg_from, kg_to, thousands=True, unit=suffix))
            for z in ZONES:
                ws.cell(9 + i, 1 + z, de_number(price_of(t, z, kg_from)))
        _footnotes(ws, 10 + len(rows), t.minimum_charge)
    elif layout == "L3":  # merged title cells and an empty column B
        ws.merge_cells("A4:J4")
        ws.merge_cells("A5:J5")
        ws.cell(8, 1, "kg").font = bold
        ws.cell(8, 3, "Einheit").font = bold
        for z in ZONES:
            ws.cell(8, 3 + z, f"Z{z}").font = bold
        for i, (kg_from, kg_to, unit) in enumerate(rows):
            ws.cell(9 + i, 1, bracket_label(kg_from, kg_to))
            ws.cell(9 + i, 3, "pauschal" if unit == "PER_SHIPMENT" else "je 100 kg")
            for z in ZONES:
                ws.cell(9 + i, 3 + z, float(price_of(t, z, kg_from))).number_format = "#,##0.00"
        _footnotes(ws, 10 + len(rows), t.minimum_charge)
    elif layout == "L4":  # small brackets per shipment, a bracket gap, "auf Anfrage"
        ws.cell(8, 1, "Gewicht").font = bold
        for z in ZONES:
            ws.cell(8, 1 + z, f"Zone {z}").font = bold
        for i, (kg_from, kg_to, unit) in enumerate(rows):
            r = 9 + i
            if unit == "PER_SHIPMENT":
                label = f"bis {kg_to} kg pauschal je Sendung"
            elif (kg_from, kg_to) == GAP_BRACKET:
                label = f"{kg_from + 1}-{kg_to - 1}"
                out.planted.append(
                    Planted(
                        file,
                        f"sheet {ws.title}, cell A{r}",
                        "BRACKET_GAP",
                        label,
                        bracket_label(kg_from, kg_to),
                        "close the gap: bracket ends at the next bracket start",
                    )
                )
            else:
                label = bracket_label(kg_from, kg_to)
            ws.cell(r, 1, label)
            for z in ZONES:
                price = price_of(t, z, kg_from)
                col = 1 + z
                if price is None:
                    ws.cell(r, col, "auf Anfrage")
                    out.planted.append(
                        Planted(
                            file,
                            f"sheet {ws.title}, cell {chr(64 + col)}{r}",
                            "PRICE_ON_REQUEST",
                            "auf Anfrage",
                            "",
                            "no price: quote goes to manual review",
                        )
                    )
                else:
                    ws.cell(r, col, float(price)).number_format = "0.00"
        _footnotes(ws, 10 + len(rows), t.minimum_charge)
    else:  # L5: two tables on one sheet, the second one with an overlapping validity
        row = 8
        for k, version in enumerate(versions):
            if k == 0:
                ws.cell(row, 1, f"Tabelle A – {_validity_text(version)}").font = bold
            else:
                shown = de_date(date(version.valid_from.year - 1, 12, 1))
                ws.cell(row, 1, f"Tabelle B – gültig ab {shown}").font = bold
                out.planted.append(
                    Planted(
                        file,
                        f"sheet {ws.title}, cell A{row}",
                        "OVERLAPPING_VALIDITY",
                        f"gültig ab {shown}",
                        f"{version.valid_from} to {version.valid_to}",
                        "table A runs to 31.12.; table B starts 01.01. as in the contract; review",
                    )
                )
            ws.cell(row + 1, 1, "Gewicht (kg)").font = bold
            for z in ZONES:
                ws.cell(row + 1, 1 + z, f"Zone {z}").font = bold
            for i, (kg_from, kg_to, _) in enumerate(brackets(version)):
                ws.cell(row + 2 + i, 1, bracket_label(kg_from, kg_to))
                for z in ZONES:
                    ws.cell(
                        row + 2 + i, 1 + z, float(price_of(version, z, kg_from))
                    ).number_format = "0.00"
            row += len(rows) + 4
        last_day = date(versions[-1].valid_to.year - 1, 12, 31)
        ws["A5"] = f"gültig vom {de_date(versions[0].valid_from)} bis {de_date(last_day)}"
        _footnotes(ws, row, t.minimum_charge)
    for v in later or []:
        ws = wb.create_sheet(f"KT-{no} {version_year(v.valid_to)}")
        _standard_sheet(ws, v, company, bold, _validity_text(v))
        ws["A4"] = f"{v.name} {version_year(v.valid_to)} für {customer_name}"
    return xlsx_bytes(wb, fixed_datetime(cfg), company["name"])


def render_tariffs(
    cfg,
    tariffs: list[Tariff],
    zone_map_rows: list[dict],
    company: dict,
    customer_names: dict[str, str],
) -> Output:
    out = Output()
    out.add(STANDARD_FILE, render_standard(cfg, tariffs, zone_map_rows, company))
    kt = sorted({t.owner_ref for t in tariffs if t.owner == "CUSTOMER"})
    layouts = layout_of(kt)
    for no in kt:
        versions = sorted([t for t in tariffs if t.owner_ref == no], key=lambda t: t.valid_from)
        layout_versions = [v for v in versions if not v.tariff_id.endswith("-2027")]
        later = [v for v in versions if v.tariff_id.endswith("-2027")]
        data = render_customer(
            cfg, no, layouts[no], layout_versions, company, customer_names[no], out, later
        )
        out.add(versions[0].file, data)
    out.add(GROUP_FILE, render_group(cfg, tariffs, company))
    return out
