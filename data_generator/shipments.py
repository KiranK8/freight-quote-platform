"""Shipment history: 24 monthly files, about 8,000 shipments from 2024-11 to 2026-10.

Each shipment is priced with the reference pricer using the versions valid on its date,
then the base freight gets +/- 6 % noise (prices in real life are never exactly the list).
1 % get odd prices (half, double, wrong zone). The 14 shipments of the example lane
(customer 4711, PLZ2 20 -> 80, 2001-2500 kg) have fixed net prices per 100 kg.
Old system files (2024-11 to 2025-04) are fixed width in cp1252 with old column names;
newer files are CSV (UTF-8, ";", German decimals). Planted data errors are logged.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import holidays

from data_generator.common import (
    D,
    Output,
    Planted,
    csv_bytes,
    de_number,
    excel_serial,
    fixed_width_bytes,
    money,
    np_rng,
    py_rng,
    round_to,
)
from data_generator.model import Customer, PriceBook
from data_generator.pricing_reference import PriceOnRequest, PriceResult, Request, price
from data_generator.reference import MemoryGeoRepository, Reference
from pricing_engine.geo import zone_for

FIRST_CSV_MONTH = date(2025, 5, 1)
SERVICE_DE = {"GROUPAGE": "Stückgut", "PART_LOAD": "Teilladung", "FTL": "Komplettladung"}
SERVICE_OLD = {"GROUPAGE": "STG", "PART_LOAD": "TL", "FTL": "FTL"}
LEVEL_OLD = {"STANDARD": "STD", "EXPRESS": "EXP", "FIXED_DAY": "FTG", "FIXED_TIME": "FZT"}
LEVEL_DE = {
    "STANDARD": "Standard",
    "EXPRESS": "Express",
    "FIXED_DAY": "Fixtag",
    "FIXED_TIME": "Fixzeit",
}
PACK_DE = {
    "EUP": "Europalette",
    "HALF_PAL": "Halbpalette",
    "IND_PAL": "Industriepalette",
    "GITTERBOX": "Gitterbox",
    "CARTON": "Karton",
}
PACK_OLD = {"EUP": "EP", "HALF_PAL": "HP", "IND_PAL": "IP", "GITTERBOX": "GB", "CARTON": "KT"}
EXTRA_TEXT = {
    "AVIS": "Avis",
    "TAIL_LIFT_DELIVERY": "HB",
    "TAIL_LIFT_PICKUP": "HB Abholung",
    "ADR": "ADR",
    "EXPRESS": "Express",
    "FIXED_DAY": "Fixtermin",
    "FIXED_TIME": "Fixzeit",
    "ISLAND": "Insel",
    "WAITING_TIME": "Wartezeit",
}
UNKNOWN_CHARGE = ("Messezuschlag", Decimal("35.00"))


@dataclass
class Shipment:
    shipment_no: str
    ship_date: date
    customer_no: str
    customer_text: str
    from_plz: str
    to_plz: str
    zone: int
    road_km: int
    service_level: str
    packaging: str
    pallets: int
    stackable: bool
    actual_kg: int
    volume_m3: Decimal
    ldm: Decimal
    request: Request
    result: PriceResult
    list_base: Decimal  # base freight from the price list (true zone, no noise)
    odd_price: str = ""
    is_example_lane: bool = False
    file: str = ""
    planted: list[str] = field(default_factory=list)

    @property
    def service_type(self) -> str:
        return self.result.service_type


def month_file(d: date) -> str:
    ext = "csv" if d >= FIRST_CSV_MONTH else "txt"
    return f"shipments/shipments_{d:%Y-%m}.{ext}"


def working_days(start: date, end: date) -> list[date]:
    public = holidays.country_holidays("DE", years=range(start.year, end.year + 1))
    days, d = [], start
    while d <= end:
        if d.weekday() != 6 and d not in public:
            days.append(d)
        d += timedelta(days=1)
    return days


class HistoryBuilder:
    def __init__(
        self, cfg: dict[str, Any], ref: Reference, book: PriceBook, customers: list[Customer]
    ):
        self.cfg = cfg
        self.s = cfg["shipments"]
        self.ref = ref
        self.book = book
        self.geo = MemoryGeoRepository(ref)
        self.customers = customers
        self.rng = py_rng(cfg["seed"], "shipments")
        self.nrng = np_rng(cfg["seed"], "shipments-np")
        self.areas = ref.plz_by_area()
        self.catch_plz = [p for a in ref.catchment for p in self.areas.get(a, [])]
        self.all_areas = sorted(self.areas)
        self.non_catch_areas = [a for a in self.all_areas if a not in ref.catchment]
        self.favourites = {
            c.customer_no: self.rng.sample(
                self.non_catch_areas,
                self.rng.randint(
                    self.s["favourite_lanes"]["min"], self.s["favourite_lanes"]["max"]
                ),
            )
            for c in customers
        }
        exp = D(self.s["customer_weight_exponent"])
        order = list(customers)
        self.rng.shuffle(order)
        self.customer_weight = {
            c.customer_no: float(D(1) / D(i + 1) ** exp) for i, c in enumerate(order)
        }
        self.ex = cfg["example"]

    # --- choices -------------------------------------------------------------------------

    def active_until(self, c: Customer) -> date:
        if c.status == "INACTIVE":
            return date(2025, 5, 31)
        if c.status == "BLOCKED":
            return date(2026, 8, 31)
        return date(2099, 1, 1)

    def pick_customer(self, day: date) -> Customer:
        active = [c for c in self.customers if day <= self.active_until(c)]
        return self.rng.choices(active, [self.customer_weight[c.customer_no] for c in active])[0]

    def pick(self, weights: dict[str, float]) -> str:
        keys = sorted(weights)
        return self.rng.choices(keys, [float(weights[k]) for k in keys])[0]

    def random_plz(self, area: str | None = None) -> str:
        return self.rng.choice(self.areas[area or self.rng.choice(self.all_areas)])

    def lane(self, c: Customer) -> tuple[str, str]:
        direction = self.pick(self.s["direction"])
        home = c.plz if c.plz[:2] in self.ref.catchment else self.rng.choice(self.catch_plz)
        if self.rng.random() < self.s["favourite_lane_share"]:
            far = self.random_plz(self.rng.choice(self.favourites[c.customer_no]))
        else:
            far = self.random_plz()
        if direction == "OUT":
            return home, far
        if direction == "IN":
            return far, home
        return self.random_plz(self.rng.choice(self.non_catch_areas)), self.random_plz(
            self.rng.choice(self.non_catch_areas)
        )

    def goods(self, stype: str) -> tuple[str, int, bool, int, Decimal, Decimal]:
        """packaging, pallets, stackable, actual kg, volume m3, ldm."""
        r = self.rng
        if stype == "GROUPAGE":
            kg = int(min(max(self.nrng.lognormal(math.log(350), 1.0), 3), 2950))
            if kg < 60 and r.random() < 0.8:
                return "CARTON", 0, True, kg, round_to(D(kg) / 150, 3), Decimal("0.00")
            pack = self.pick({"EUP": 0.80, "GITTERBOX": 0.10, "IND_PAL": 0.05, "HALF_PAL": 0.05})
            pallets = min(max(math.ceil(kg / r.uniform(150, 700)), 1), 6)
        elif stype == "PART_LOAD":
            pack, pallets = "EUP", r.randint(7, 25)
            kg = r.randint(pallets * 150, min(pallets * 600, 14500))
        else:
            pack, pallets = "EUP", r.randint(26, 33)
            kg = r.randint(8000, 23500)
        p = self.ref.packaging[pack]
        stackable = stype == "GROUPAGE" and (p.default_stackable or r.random() < 0.2)
        height = p.max_height_cm / 100 if pack == "GITTERBOX" else D(f"{r.uniform(0.8, 1.8):.2f}")
        area = p.length_cm * p.width_cm / 10000
        volume = round_to(pallets * area * height, 3)
        ldm = round_to(
            pallets
            * area
            / self.book.rules["LDM_DIVISOR"]
            * (self.book.rules["STACKABLE_LDM_FACTOR"] if stackable else 1),
            2,
        )
        return pack, pallets, stackable, kg, volume, ldm

    def extras(self, stype: str, pallets: int) -> dict[str, Any]:
        r, sh = self.rng, self.s["extras_share"]
        small = stype == "GROUPAGE"
        return {
            "avis": r.random() < sh["avis"],
            "tail_lift_delivery": small and r.random() < sh["tail_lift_delivery"],
            "tail_lift_pickup": small and r.random() < sh["tail_lift_pickup"],
            "pallets_exchanged": pallets if pallets and r.random() < sh["pallet_exchange"] else 0,
            "adr": stype != "FTL" and r.random() < sh["adr"],
            "goods_value": D(r.randint(20, 500) * 100) if r.random() < sh["insurance"] else None,
            "waiting_minutes": r.randint(35, 150) if r.random() < sh["waiting_time"] else 0,
        }

    # --- one shipment ------------------------------------------------------------------------

    def is_reserved_lane(
        self, c: Customer, frm: str, to: str, stype: str, kg: int, day: date
    ) -> bool:
        """Random shipments must not add to the example customer's lane in the history window."""
        return (
            c.customer_no == self.ex["customer_no"]
            and stype == "GROUPAGE"
            and frm[:2] == self.ex["plz"][:2]
            and to[:2] == self.ex["lane_to_plz2"]
            and 2000 < kg <= 2500
            and day >= date(2025, 11, 1)
        )

    def random_shipment(self, day: date) -> Shipment:
        c = self.pick_customer(day)
        while True:
            frm, to = self.lane(c)
            if frm == to:
                continue
            zres = zone_for(self.geo, frm, to, on_date=day)
            stype = self.pick(self.s["service_mix"])
            pack, pallets, stackable, kg, volume, ldm = self.goods(stype)
            level = self.pick(self.s["service_level_mix"]) if stype == "GROUPAGE" else "STANDARD"
            island = (
                self.ref.postcodes[frm].island_surcharge or self.ref.postcodes[to].island_surcharge
            )
            req = Request(
                day,
                c.customer_no,
                frm,
                to,
                zres.zone,
                zres.km,
                D(kg),
                volume,
                ldm,
                service_level=level,
                island=island,
                **self.extras(stype, pallets),
            )
            try:
                plain = price(self.book, req)
            except PriceOnRequest:
                continue
            if plain.service_type != stype:
                continue
            if self.is_reserved_lane(c, frm, to, stype, plain.chargeable_kg, day):
                continue
            noise = D(self.s["noise_pct"]) / 100
            factor = round_to(1 + D(self.rng.uniform(-float(noise), float(noise))), 4)
            result = price(self.book, req, base_factor=factor)
            return Shipment(
                "",
                day,
                c.customer_no,
                self.customer_text(c, day),
                frm,
                to,
                zres.zone,
                zres.km,
                level,
                pack,
                pallets,
                stackable,
                kg,
                volume,
                ldm,
                req,
                result,
                plain.tariff_base,
            )

    def customer_text(self, c: Customer, day: date) -> str:
        if day < FIRST_CSV_MONTH:
            return c.legacy_name if self.rng.random() < 0.7 else self.rng.choice(c.aliases)
        return c.name if self.rng.random() < 0.5 else self.rng.choice(c.aliases)

    def lane_shipments(self, days: list[date]) -> list[Shipment]:
        """The 14 example-lane shipments with their fixed net prices per 100 kg."""
        ex = self.ex
        c = [x for x in self.customers if x.customer_no == ex["customer_no"]][0]
        rng = py_rng(self.cfg["seed"], "example-lane")
        window = [d for d in days if ex["lane_from_date"] <= d <= ex["lane_to_date"]]
        rates = [D(v) for v in ex["lane_net_per_100kg"]]
        dates = sorted(rng.sample(window, len(rates)))
        order = rates[:]
        rng.shuffle(order)
        near = [p for p in self.areas[ex["plz"][:2]]]
        out = []
        for day, rate in zip(dates, order, strict=True):
            frm = ex["plz"] if rng.random() < 0.6 else rng.choice(near)
            to = rng.choice(self.areas[ex["lane_to_plz2"]])
            cw = rng.choice([2100, 2200, 2300, 2400, 2500])
            kg = cw - rng.randint(1, 99)
            pallets = 3
            volume = round_to(D(pallets) * D("0.96") * D(f"{rng.uniform(1.0, 1.6):.2f}"), 3)
            ldm = Decimal("1.20")
            zres = zone_for(self.geo, frm, to, on_date=day)
            req = Request(
                day,
                c.customer_no,
                frm,
                to,
                zres.zone,
                zres.km,
                D(kg),
                volume,
                ldm,
                avis=rng.random() < 0.3,
                pallets_exchanged=pallets if rng.random() < 0.5 else 0,
            )
            plain = price(self.book, req)
            assert plain.service_type == "GROUPAGE" and plain.chargeable_kg == cw
            target = money(rate * cw / 100)
            pct = plain.net_freight / plain.base_freight if plain.base_freight else D(1)
            base = money(target / pct) - D("0.05")
            while True:
                trial = price(self.book, req, base_override=base)
                if trial.net_freight >= target:
                    break
                base += D("0.01")
            assert trial.net_freight == target, (trial.net_freight, target)
            out.append(
                Shipment(
                    "",
                    day,
                    c.customer_no,
                    self.customer_text(c, day),
                    frm,
                    to,
                    zres.zone,
                    zres.km,
                    "STANDARD",
                    "EUP",
                    pallets,
                    False,
                    kg,
                    volume,
                    ldm,
                    req,
                    trial,
                    plain.tariff_base,
                    is_example_lane=True,
                )
            )
        return out

    # --- the whole history ------------------------------------------------------------------

    def build(self) -> list[Shipment]:
        h = self.cfg["history"]
        days = working_days(h["start"], h["end"])
        season = {k: float(v) for k, v in self.s["season"].items()}
        growth = float(self.s["growth_per_year"])
        weights = []
        for d in days:
            w = float(self.s["saturday_weight"]) if d.weekday() == 5 else 1.0
            w *= season.get(f"{d.month:02d}", 1.0)
            w *= growth ** ((d - h["start"]).days / 365.25)
            weights.append(w)
        total = sum(weights)
        picks = self.nrng.choice(
            len(days), size=self.s["base_count"], p=[w / total for w in weights]
        )
        shipments = [self.random_shipment(days[i]) for i in sorted(int(x) for x in picks)]
        self.add_odd_prices(shipments)
        shipments += self.lane_shipments(days)
        shipments.sort(
            key=lambda s: (s.ship_date, s.customer_no, s.from_plz, s.to_plz, s.actual_kg)
        )
        for n, s in enumerate(shipments, start=1):
            s.shipment_no = f"SN{s.ship_date:%y%m}{n:05d}"
            s.file = month_file(s.ship_date)
        return shipments

    def add_odd_prices(self, shipments: list[Shipment]) -> None:
        rng = py_rng(self.cfg["seed"], "odd-prices")
        count = round(self.s["odd_price_share"] * len(shipments))
        for s in rng.sample(shipments, count):
            kind = rng.choice(
                ["HALF", "DOUBLE", "WRONG_ZONE"]
                if s.service_type == "GROUPAGE"
                else ["HALF", "DOUBLE"]
            )
            if kind == "WRONG_ZONE":
                zone = s.zone + 2 if s.zone <= 6 else s.zone - 2
                try:
                    s.result = price(self.book, s.request, price_zone=zone)
                except PriceOnRequest:
                    kind = "DOUBLE"
            if kind != "WRONG_ZONE":
                s.result = price(
                    self.book, s.request, base_factor=D("0.5") if kind == "HALF" else D(2)
                )
            s.odd_price = kind


# --- rendering ---------------------------------------------------------------------------------


def extras_text(s: Shipment, old: bool, negative: str | None = None) -> str:
    sep = "/" if old else "; "
    parts = []
    for code, amount in s.result.extras.items():
        shown = -amount if code == negative else amount
        if code == "PALLET_EXCHANGE":
            unit = money(amount / s.request.pallets_exchanged)
            unit = -unit if code == negative else unit
            parts.append(f"PT {s.request.pallets_exchanged}x{de_number(unit)}")
        else:
            label = EXTRA_TEXT[code]
            parts.append(f"{label.upper() if old else label} {de_number(shown, thousands=False)}")
    return sep.join(parts)


CSV_HEADER = [
    "Sendungsnr",
    "Versanddatum",
    "Kunde",
    "PLZ_Abgang",
    "PLZ_Empfang",
    "Leistungsart",
    "Servicelevel",
    "Paletten",
    "Verpackung",
    "Gewicht_kg",
    "Volumen_m3",
    "Lademeter",
    "Frachtpfl_Gewicht_kg",
    "Zone",
    "Grundfracht",
    "Rabatt",
    "Dieselzuschlag",
    "Maut",
    "Nebenleistungen",
    "Versicherung",
    "Netto_Gesamt",
    "Kosten_Subunternehmer",
]
OLD_COLUMNS = [
    ("SENDNR", 12, "L"),
    ("DATUM", 9, "L"),
    ("KUNDE", 44, "L"),
    ("VONPLZ", 7, "L"),
    ("NACHPLZ", 8, "L"),
    ("ART", 4, "L"),
    ("SERV", 5, "L"),
    ("PAL", 4, "R"),
    ("VP", 3, "L"),
    ("KG", 7, "R"),
    ("CBM", 8, "R"),
    ("LDM", 6, "R"),
    ("FPKG", 7, "R"),
    ("ZO", 3, "R"),
    ("FRACHT", 10, "R"),
    ("RABATT", 9, "R"),
    ("DIESEL", 9, "R"),
    ("MAUT", 9, "R"),
    ("NEBENKOSTEN", 80, "L"),
    ("VERS", 8, "R"),
    ("NETTO", 10, "R"),
    ("KOSTEN", 10, "R"),
]


def row_values(s: Shipment, old: bool, issue: dict[str, Any]) -> list[Any]:
    r = s.result
    day = issue.get("date") or (
        s.ship_date.strftime("%Y%m%d") if old else s.ship_date.strftime("%d.%m.%Y")
    )
    extras = extras_text(s, old, issue.get("negative"))
    if "unknown" in issue:
        name, amount = UNKNOWN_CHARGE
        extras = (extras + ("/" if old else "; ") if extras else "") + f"{name} {de_number(amount)}"
    discount = r.discount if old else -r.discount
    ldm = "" if issue.get("missing_ldm") else de_number(s.ldm, 2, thousands=False)
    values = [
        s.shipment_no,
        day,
        s.customer_text,
        issue.get("from", s.from_plz),
        issue.get("to", s.to_plz),
        SERVICE_OLD[s.service_type] if old else SERVICE_DE[s.service_type],
        LEVEL_OLD[s.service_level] if old else LEVEL_DE[s.service_level],
        s.pallets,
        (PACK_OLD if old else PACK_DE)[s.packaging],
        issue.get("kg", s.actual_kg),
        de_number(s.volume_m3, 3, thousands=False),
        ldm,
        r.chargeable_kg,
        s.zone,
        de_number(r.base_freight, thousands=not old),
        de_number(discount, thousands=not old),
        de_number(r.diesel, thousands=not old),
        de_number(r.toll, thousands=not old),
        extras,
        de_number(r.insurance, thousands=not old),
        de_number(r.net_total, thousands=not old),
        de_number(r.cost_total, thousands=not old),
    ]
    return values


def plant_issues(cfg: dict[str, Any], ref: Reference, shipments: list[Shipment]) -> dict[str, dict]:
    """Choose the rows that get a planted data error: shipment_no -> issue details."""
    rng = py_rng(cfg["seed"], "shipment-issues")
    counts = cfg["shipments"]["planted"]
    free = [s for s in shipments if not s.is_example_lane and not s.odd_price]
    used: set[str] = set()
    issues: dict[str, dict] = {}

    def take(kind: str, pool: list[Shipment]) -> list[Shipment]:
        pool = [s for s in pool if s.shipment_no not in used]
        chosen = sorted(rng.sample(pool, counts[kind]), key=lambda s: s.shipment_no)
        used.update(s.shipment_no for s in chosen)
        return chosen

    last_month = max(s.ship_date for s in shipments).replace(day=1)
    for s in take("duplicate", [s for s in free if s.ship_date.replace(day=1) < last_month]):
        issues.setdefault(s.shipment_no, {})["duplicate"] = True
    for s in take("weight_x10", [s for s in free if s.actual_kg * 10 <= 99999]):
        issues.setdefault(s.shipment_no, {})["kg"] = s.actual_kg * 10
    for s in take("zero_weight", free):
        issues.setdefault(s.shipment_no, {})["kg"] = 0
    for s in take("unknown_postcode", free):
        while True:
            fake = f"{s.to_plz[:2]}{rng.randint(0, 999):03d}"
            if fake not in ref.known_plz:
                break
        issues.setdefault(s.shipment_no, {})["to"] = fake
    zero = [s for s in free if s.from_plz.startswith("0") or s.to_plz.startswith("0")]
    for s in take("lost_leading_zero", zero):
        key = "from" if s.from_plz.startswith("0") else "to"
        issues.setdefault(s.shipment_no, {})[key] = getattr(s, f"{key}_plz")[1:]
    for s in take("unknown_charge", free):
        issues.setdefault(s.shipment_no, {})["unknown"] = True
    for s in take("excel_date", [s for s in free if s.ship_date >= FIRST_CSV_MONTH]):
        issues.setdefault(s.shipment_no, {})["date"] = str(excel_serial(s.ship_date))
    for s in take("missing_ldm", [s for s in free if s.ldm > 0]):
        issues.setdefault(s.shipment_no, {})["missing_ldm"] = True
    for s in take("negative_extra", [s for s in free if s.result.extras]):
        issues.setdefault(s.shipment_no, {})["negative"] = sorted(s.result.extras)[0]
    return issues


def render_shipments(cfg: dict[str, Any], ref: Reference, shipments: list[Shipment]) -> Output:
    out = Output()
    issues = plant_issues(cfg, ref, shipments)
    by_file: dict[str, list[Shipment]] = {}
    for s in shipments:
        by_file.setdefault(s.file, []).append(s)
    files = sorted(by_file)
    late: dict[str, list[Shipment]] = {f: [] for f in files}
    for s in shipments:
        if issues.get(s.shipment_no, {}).get("duplicate"):
            late[files[files.index(s.file) + 1]].append(s)

    for f in files:
        old = f.endswith(".txt")
        rows = []
        for s in by_file[f]:
            issue = issues.get(s.shipment_no, {})
            line = len(rows) + 2
            rows.append(row_values(s, old, issue))
            log_issue(out, f, line, s, issue, old)
        for s in late[f]:
            line = len(rows) + 2
            rows.append(row_values(s, old, {}))
            out.planted.append(
                Planted(
                    f,
                    f"line {line}",
                    "DUPLICATE_SHIPMENT",
                    s.shipment_no,
                    f"{s.file} line {by_file[s.file].index(s) + 2}",
                    "keep one row per shipment number",
                )
            )
        if old:
            out.add(f, fixed_width_bytes(OLD_COLUMNS, rows))
        else:
            out.add(f, csv_bytes(CSV_HEADER, rows))
    return out


def log_issue(
    out: Output, f: str, line: int, s: Shipment, issue: dict[str, Any], old: bool
) -> None:
    def add(column: str, kind: str, original: Any, correct: Any, handling: str) -> None:
        out.planted.append(
            Planted(f, f"line {line}, column {column}", kind, str(original), str(correct), handling)
        )
        s.planted.append(kind)

    if "kg" in issue:
        kind = "ZERO_WEIGHT" if issue["kg"] == 0 else "WEIGHT_X10"
        add(
            "KG" if old else "Gewicht_kg",
            kind,
            issue["kg"],
            s.actual_kg,
            "use the chargeable weight; review"
            if kind == "ZERO_WEIGHT"
            else "implausible weight: review, correct value is a tenth",
        )
    for key, column in (
        ("from", "VONPLZ" if old else "PLZ_Abgang"),
        ("to", "NACHPLZ" if old else "PLZ_Empfang"),
    ):
        if key in issue:
            correct = getattr(s, f"{key}_plz")
            kind = "LOST_LEADING_ZERO" if len(issue[key]) == 4 else "UNKNOWN_POSTCODE"
            add(
                column,
                kind,
                issue[key],
                correct,
                "pad to 5 digits"
                if kind == "LOST_LEADING_ZERO"
                else "postcode does not exist: review",
            )
    if "unknown" in issue:
        name, amount = UNKNOWN_CHARGE
        add(
            "NEBENKOSTEN" if old else "Nebenleistungen",
            "UNKNOWN_CHARGE",
            f"{name} {de_number(amount)}",
            "",
            "charge name not in the charge list: review; not in net total",
        )
    if "date" in issue:
        add(
            "Versanddatum",
            "EXCEL_SERIAL_DATE",
            issue["date"],
            s.ship_date.isoformat(),
            "convert Excel day number (base 1899-12-30)",
        )
    if issue.get("missing_ldm"):
        add(
            "LDM" if old else "Lademeter",
            "MISSING_LDM",
            "",
            s.ldm,
            "recalculate from pallets and packaging",
        )
    if "negative" in issue:
        code = issue["negative"]
        add(
            "NEBENKOSTEN" if old else "Nebenleistungen",
            "NEGATIVE_EXTRA",
            f"{code} -{de_number(s.result.extras[code])}",
            f"{code} {s.result.extras[code]}",
            "sign error: use the absolute value",
        )


def log_odd_prices(out: Output, shipments: list[Shipment]) -> None:
    lines: dict[str, int] = {}
    for s in shipments:
        lines[s.file] = lines.get(s.file, 1) + 1
        if s.odd_price:
            old = s.file.endswith(".txt")
            out.planted.append(
                Planted(
                    s.file,
                    f"line {lines[s.file]}, column {'FRACHT' if old else 'Grundfracht'}",
                    f"ODD_PRICE_{s.odd_price}",
                    de_number(s.result.base_freight, thousands=False),
                    str(s.list_base),
                    "outlier: flag; exclude from lane history",
                )
            )
