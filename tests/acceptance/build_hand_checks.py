"""Hand-check workbook docs/acceptance/hand_checks.xlsx: three quotes as Excel formulas.

Sheets REQ-0001 (customer 4711), REQ-0003 (guest) and REQ-0013 (dedicated full truck).
Every input is copied from a ref table (column C names the table and row); every step is
an Excel formula (column B), so a reader can follow and recalculate it; column D is the
engine's value and column E says OK or DIFF. The same steps are calculated here with
Decimal (half-up like Excel's ROUND for positive numbers) for the HAND rows of
tests/acceptance/expected/quote_expected.csv (case REQ-0013).
How to read it: docs/acceptance/hand_checks.md.

Usage (venv active, database running):  python -m tests.acceptance.build_hand_checks
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from common.contracts.messages import AuthContext
from common.contracts.service import submit
from common.db import connect

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "docs" / "acceptance" / "hand_checks.xlsx"
CLOCK = date(2026, 11, 2)
D = Decimal


def r2(x: Decimal) -> Decimal:
    return x.quantize(D("0.01"), ROUND_HALF_UP)


@dataclass
class Sheet:
    """Rows of one sheet: (label, formula or value, source, engine value, python value)."""

    name: str
    title: str
    rows: list[tuple] = field(default_factory=list)
    cells: dict[str, str] = field(default_factory=dict)  # key -> cell (B<n>)
    values: dict[str, Decimal] = field(default_factory=dict)  # key -> python value

    def add(self, key: str, label: str, content, source: str = "", value=None, engine=None) -> None:
        row = len(self.rows) + 4
        self.cells[key] = f"B{row}"
        if value is not None:
            self.values[key] = value
        self.rows.append((label, content, source, engine))

    def ref(self, *keys: str) -> list[str]:
        return [self.cells[k] for k in keys]


def _one(conn, query: str, params: tuple = ()):
    row = conn.execute(query, params).fetchone()
    assert row is not None, query
    return row


def engine_option(conn, case_id: str, auth: AuthContext):
    body = json.loads((HERE / "requests" / f"{case_id}.json").read_text(encoding="utf-8"))
    with conn.transaction(force_rollback=True):
        out = submit(conn, body, auth, CLOCK)
    o = out.result.options[0]
    lines = {x.charge_code: x.amount for x in o.lines}
    cost = {c.code: c.amount for c in o.cost.lines}
    return o, lines, cost, out.result.measures


def groupage_sheet(conn, name: str, guest: bool) -> Sheet:
    auth = (
        AuthContext(kind="GUEST", captcha_verified=True)
        if guest
        else AuthContext(kind="CUSTOMER", user_id="hand-check", customer_id="4711")
    )
    o, lines, cost, m = engine_option(conn, name, auth)
    s = Sheet(name, f"{name}: worked example {'as guest' if guest else 'customer 4711'}")

    def rule(code):
        return _one(
            conn,
            "SELECT value FROM ref.conversion_rule WHERE rule_code = %s "
            "AND valid_from <= '2026-11-10' AND (valid_to IS NULL OR "
            "'2026-11-10' < valid_to)",
            (code,),
        )[0]

    def sur(code):
        return _one(
            conn,
            "SELECT surcharge_id, value, min_amount FROM ref.surcharge_rule "
            "WHERE charge_code = %s AND valid_from <= '2026-11-10' "
            "AND '2026-11-10' < valid_to",
            (code,),
        )

    def extra(code):
        return _one(
            conn,
            "SELECT value FROM ref.cost_extra WHERE charge_code = %s "
            "AND valid_from <= '2026-11-10' AND '2026-11-10' < valid_to",
            (code,),
        )[0]

    line = _one(
        conn,
        "SELECT tariff_line_id, price, cell_ref FROM ref.tariff_line "
        "WHERE tariff_line_id = 'STD-20260101/7/2000'",
    )
    minimum = _one(conn, "SELECT minimum_charge FROM ref.tariff WHERE tariff_id = 'STD-20260101'")[
        0
    ]
    index = _one(conn, "SELECT price_eur_per_l FROM ref.diesel_index WHERE month = '2026-10-01'")[0]
    band = _one(
        conn,
        "SELECT price_from, price_to, surcharge_pct FROM ref.diesel_floater_band "
        "WHERE price_from <= %s AND %s < price_to",
        (index, index),
    )
    vat = _one(conn, "SELECT rate FROM ref.vat_rate WHERE country = 'DE' AND valid_to IS NULL")[0]
    crate = _one(
        conn,
        "SELECT cost, cell_ref FROM ref.cost_rate WHERE service_type = 'GROUPAGE' "
        "AND sub_id = 'SUB1' AND zone = 7 AND kg_from = 2000 "
        "AND valid_from = '2026-01-01'",
    )
    toll_cat = sur("TOLL")
    if guest:
        discount_pct, toll_pct, toll_src = D(0), toll_cat[1], f"ref.surcharge_rule {toll_cat[0]}"
        hist = _one(
            conn,
            "SELECT list_p10, list_p90, n FROM ref.lane_price_history WHERE "
            "scope = 'ALL' AND from_plz2 = '20' AND to_plz2 = '80' AND "
            "band_code = 'KG_2500'",
        )
        hist_src = "ref.lane_price_history ALL 20->80 GROUPAGE KG_2500 (list_p10 / list_p90)"
    else:
        k = _one(
            conn,
            "SELECT contract_id, discount_pct, toll_value FROM ref.customer_contract "
            "WHERE contract_id = 'RV-2026-4711'",
        )
        discount_pct, toll_pct, toll_src = k[1], k[2], f"ref.customer_contract {k[0]}"
        hist = _one(
            conn,
            "SELECT p10, p90, n FROM ref.lane_price_history WHERE scope = "
            "'CUSTOMER' AND customer_no = '4711' AND from_plz2 = '20' AND "
            "to_plz2 = '80' AND band_code = 'KG_2500'",
        )
        hist_src = "ref.lane_price_history CUSTOMER 4711 20->80 GROUPAGE KG_2500 (p10 / p90)"
    a, t, pe, ins = sur("AVIS"), sur("TAIL_LIFT_DELIVERY"), sur("PALLET_EXCHANGE"), sur("INSURANCE")

    s.add("q", "Pallets (Euro pallets)", 4, "request REQ body: lines[0].quantity")
    s.add("l", "Length cm", 120, "request (EUP default: ref.packaging_type EUP)")
    s.add("w", "Width cm", 80, "request (EUP default: ref.packaging_type EUP)")
    s.add("h", "Height cm", 150, "request lines[0].height_cm")
    s.add("kg", "Actual weight kg", 1450, "request lines[0].total_weight_kg")
    s.add("cbm", "CBM_TO_KG (kg per m3)", rule("CBM_TO_KG"), "ref.conversion_rule CBM_TO_KG")
    s.add("div", "LDM_DIVISOR (m)", rule("LDM_DIVISOR"), "ref.conversion_rule LDM_DIVISOR")
    s.add("ldmkg", "LDM_TO_KG (kg per ldm)", rule("LDM_TO_KG"), "ref.conversion_rule LDM_TO_KG")
    s.add(
        "round",
        "GROUPAGE_ROUND_KG",
        rule("GROUPAGE_ROUND_KG"),
        "ref.conversion_rule GROUPAGE_ROUND_KG",
    )
    s.add(
        "price",
        "Price per 100 kg, zone 7, 2001-2500 kg",
        line[1],
        f"ref.tariff_line {line[0]} (cell {line[2]})",
    )
    s.add("min", "Minimum charge", minimum, "ref.tariff STD-20260101")
    s.add(
        "disc",
        "Discount %",
        discount_pct,
        "guest: no contract" if guest else "ref.customer_contract RV-2026-4711",
    )
    s.add("idx", "Diesel index October 2026 (EUR/l)", index, "ref.diesel_index 2026-10-01")
    s.add(
        "dpct",
        "Diesel floater %",
        band[2],
        f"ref.diesel_floater_band {band[0]} <= index < {band[1]}",
    )
    s.add("tpct", "Toll %", toll_pct, toll_src)
    s.add("avis", "Avis", a[1], f"ref.surcharge_rule {a[0]}")
    s.add("tail", "Tail lift at delivery", t[1], f"ref.surcharge_rule {t[0]}")
    s.add("pal", "Pallet exchange per pallet", pe[1], f"ref.surcharge_rule {pe[0]}")
    s.add("ipct", "Insurance % of goods value", ins[1], f"ref.surcharge_rule {ins[0]}")
    s.add("imin", "Insurance minimum", ins[2], f"ref.surcharge_rule {ins[0]}")
    s.add("goods", "Goods value EUR", 18000, "request goods_value_eur")
    s.add("vat", "VAT %", vat, "ref.vat_rate DE from 2021-01-01")
    s.add(
        "crate",
        "Cost per 100 kg (SUB1, zone 7, 2001-2500 kg)",
        crate[0],
        f"ref.cost_rate GROUPAGE SUB1 zone 7 2000 (cell {crate[1]})",
    )
    s.add("cavis", "Cost Avis", extra("AVIS"), "ref.cost_extra AVIS")
    s.add(
        "ctail", "Cost tail lift", extra("TAIL_LIFT_DELIVERY"), "ref.cost_extra TAIL_LIFT_DELIVERY"
    )
    s.add(
        "cpal",
        "Cost pallet exchange per pallet",
        extra("PALLET_EXCHANGE"),
        "ref.cost_extra PALLET_EXCHANGE",
    )
    s.add("cins", "Cost insurance premium %", extra("INSURANCE"), "ref.cost_extra INSURANCE")
    s.add("ctoll", "Catalogue toll % (cost)", toll_cat[1], f"ref.surcharge_rule {toll_cat[0]}")
    s.add("p10", "History p10", hist[0], hist_src)
    s.add("p90", "History p90", hist[1], hist_src)
    c = s.cells
    s.add(
        "vol",
        "Volume m3 = L x W x H / 1,000,000 x pallets",
        f"=ROUND({c['l']}*{c['w']}*{c['h']}/1000000*{c['q']},3)",
        "step 3",
        engine=m.volume_m3,
    )
    s.add(
        "ldm",
        "Loading metres = L x W / 10,000 / divisor x pallets",
        f"=ROUND({c['l']}*{c['w']}/10000/{c['div']}*{c['q']},2)",
        "step 3",
        engine=m.ldm,
    )
    c = s.cells
    s.add(
        "charge",
        "Chargeable kg = highest of actual, volume and ldm weight, up to 100 kg",
        f"=ROUNDUP(ROUNDUP(MAX({c['kg']},{c['vol']}*{c['cbm']},{c['ldm']}*{c['ldmkg']}),0)"
        f"/{c['round']},0)*{c['round']}",
        "steps 3-4",
        engine=m.chargeable_kg,
    )
    c = s.cells
    s.add(
        "base",
        "Base freight = chargeable / 100 x price",
        f"=ROUND({c['charge']}/100*{c['price']},2)",
        "step 7",
        engine=lines["BASE_FREIGHT"],
    )
    c = s.cells
    s.add(
        "dval",
        "Discount = base x discount %",
        f"=ROUND({c['base']}*{c['disc']}/100,2)",
        "step 8",
        engine=-lines.get("DISCOUNT", D(0)),
    )
    c = s.cells
    s.add(
        "net",
        "Net base = max(base - discount, minimum)",
        f"=MAX({c['base']}-{c['dval']},{c['min']})",
        "step 8",
        engine=o.net_base,
    )
    c = s.cells
    s.add(
        "diesel",
        "Diesel = net base x floater %",
        f"=ROUND({c['net']}*{c['dpct']}/100,2)",
        "step 10",
        engine=lines["DIESEL"],
    )
    s.add(
        "toll",
        "Toll = net base x toll %",
        f"=ROUND({c['net']}*{c['tpct']}/100,2)",
        "step 11",
        engine=lines["TOLL"],
    )
    s.add(
        "pals",
        "Pallet exchange = per pallet x pallets",
        f"=ROUND({c['pal']}*{c['q']},2)",
        "step 9",
        engine=lines["PALLET_EXCHANGE"],
    )
    s.add(
        "insv",
        "Insurance = max(goods value x %, minimum)",
        f"=MAX(ROUND({c['goods']}*{c['ipct']}/100,2),{c['imin']})",
        "step 9",
        engine=lines["INSURANCE"],
    )
    c = s.cells
    s.add(
        "total",
        "Net total (sum of the lines)",
        f"={c['net']}+{c['diesel']}+{c['toll']}+{c['avis']}+{c['tail']}+{c['pals']}+{c['insv']}",
        "step 12",
        engine=o.net_total,
    )
    c = s.cells
    s.add(
        "vatv",
        "VAT = net total x VAT % (rounded once)",
        f"=ROUND({c['total']}*{c['vat']}/100,2)",
        "step 12",
        engine=o.vat,
    )
    c = s.cells
    s.add(
        "gross", "Gross = net + VAT", f"={c['total']}+{c['vatv']}", "step 12", engine=o.gross_total
    )
    s.add(
        "cf",
        "Cost freight = chargeable / 100 x cost rate",
        f"=ROUND({c['charge']}/100*{c['crate']},2)",
        "step 13",
        engine=cost["FREIGHT"],
    )
    c = s.cells
    s.add(
        "cd",
        "Cost diesel = cost freight x floater %",
        f"=ROUND({c['cf']}*{c['dpct']}/100,2)",
        "step 13",
        engine=cost["DIESEL"],
    )
    s.add(
        "ct",
        "Cost toll = cost freight x catalogue toll %",
        f"=ROUND({c['cf']}*{c['ctoll']}/100,2)",
        "step 13",
        engine=cost["TOLL"],
    )
    s.add(
        "cx",
        "Cost extras = Avis + tail lift + pallets + insurance premium",
        f"={c['cavis']}+{c['ctail']}+ROUND({c['cpal']}*{c['q']},2)"
        f"+ROUND({c['goods']}*{c['cins']}/100,2)",
        "step 13",
    )
    c = s.cells
    s.add(
        "ctot",
        "Cost total",
        f"={c['cf']}+{c['cd']}+{c['ct']}+{c['cx']}",
        "step 13",
        engine=o.cost.total,
    )
    c = s.cells
    s.add(
        "margin",
        "Margin % = (net - cost) / net x 100",
        f"=ROUND(({c['total']}-{c['ctot']})/{c['total']}*100,1)",
        "step 14",
        engine=D(str(round(o.margin_pct, 1))),
    )
    measure = "net base" if not guest else "base before discount"
    s.add(
        "hval",
        f"Per 100 kg ({measure})",
        f"=ROUND({c['net'] if not guest else c['base']}/({c['charge']}/100),2)",
        "step 15",
        engine=D(str(round(o.history.value, 2))),
    )
    c = s.cells
    s.add(
        "hres",
        "History result",
        f'=IF({c["hval"]}<{c["p10"]},"BELOW",IF({c["hval"]}>{c["p90"]},"ABOVE","WITHIN"))',
        "step 15",
        engine=o.history.verdict,
    )
    return s


def ftl_sheet(conn) -> tuple[Sheet, dict]:
    o, lines, cost, m = engine_option(
        conn, "REQ-0013", AuthContext(kind="GUEST", captcha_verified=True)
    )
    s = Sheet("REQ-0013", "REQ-0013: dedicated full truck as guest, 20457 -> 80331")

    def rule(code):
        return _one(
            conn,
            "SELECT value FROM ref.conversion_rule WHERE rule_code = %s AND valid_to IS NULL",
            (code,),
        )[0]

    straight = _one(
        conn,
        "SELECT straight_km FROM ref.distance_cache WHERE from_plz = '20457' AND to_plz = '80331'",
    )[0]
    rate = _one(
        conn,
        "SELECT price_per_km, min_price, cell_ref FROM ref.ftl_rate WHERE "
        "vehicle = '12t' AND km_from = 750 AND valid_from = '2026-01-01'",
    )
    toll = _one(
        conn,
        "SELECT t.ct_per_km, v.toll_weight_class FROM ref.vehicle_toll_class v "
        "JOIN ref.toll_rate t ON (t.weight_class, t.axles, t.emission_class) = "
        "(v.toll_weight_class, v.toll_axles, v.toll_emission_class) AND "
        "t.co2_class = 1 AND t.valid_from = '2026-01-01' WHERE v.vehicle = '12t'",
    )
    cost_km = _one(
        conn,
        "SELECT cost FROM ref.cost_rate WHERE service_type = 'FTL' AND "
        "vehicle = '12t' AND km_from = 750 AND valid_from = '2026-01-01'",
    )[0]
    dpct = _one(
        conn,
        "SELECT surcharge_pct FROM ref.diesel_floater_band WHERE price_from <= "
        "1.620 AND 1.620 < price_to",
    )[0]
    cat = _one(
        conn,
        "SELECT value FROM ref.surcharge_rule WHERE charge_code = 'TOLL' AND "
        "valid_from = '2026-01-01'",
    )[0]
    vat = _one(conn, "SELECT rate FROM ref.vat_rate WHERE country = 'DE' AND valid_to IS NULL")[0]
    v = {
        "q": D(10),
        "l": D(120),
        "w": D(80),
        "h": D(150),
        "kg": D(5000),
        "cbm": rule("CBM_TO_KG"),
        "div": rule("LDM_DIVISOR"),
        "ldmkg": rule("LDM_TO_KG"),
        "v75kg": rule("VEHICLE_7_5T_MAX_KG"),
        "v75ldm": rule("VEHICLE_7_5T_MAX_LDM"),
        "v12kg": rule("VEHICLE_12T_MAX_KG"),
        "v12ldm": rule("VEHICLE_12T_MAX_LDM"),
        "straight": straight,
        "detour": rule("DETOUR_FACTOR"),
        "rate": rate[0],
        "minp": rate[1],
        "dpct": dpct,
        "share": rule("TOLL_KM_SHARE"),
        "ct": toll[0],
        "vat": vat,
        "ckm": cost_km,
        "cat": cat,
    }
    src = {
        "q": "request lines[0].quantity",
        "l": "request",
        "w": "request",
        "h": "request",
        "kg": "request lines[0].total_weight_kg",
        "cbm": "ref.conversion_rule CBM_TO_KG",
        "div": "ref.conversion_rule LDM_DIVISOR",
        "ldmkg": "ref.conversion_rule LDM_TO_KG",
        "v75kg": "ref.conversion_rule VEHICLE_7_5T_MAX_KG",
        "v75ldm": "ref.conversion_rule VEHICLE_7_5T_MAX_LDM",
        "v12kg": "ref.conversion_rule VEHICLE_12T_MAX_KG",
        "v12ldm": "ref.conversion_rule VEHICLE_12T_MAX_LDM",
        "straight": "ref.distance_cache 20457 -> 80331 (straight_km)",
        "detour": "ref.conversion_rule DETOUR_FACTOR",
        "rate": f"ref.ftl_rate 12t over 750 km 2026 (cell {rate[2]})",
        "minp": "ref.ftl_rate 12t minimum price 2026",
        "dpct": "ref.diesel_floater_band (October 2026 index 1.620)",
        "share": "ref.conversion_rule TOLL_KM_SHARE",
        "ct": f"ref.toll_rate {toll[1]}, CO2 class 1, 2026 (via ref.vehicle_toll_class 12t)",
        "vat": "ref.vat_rate DE",
        "ckm": "ref.cost_rate FTL 12t over 750 km 2026",
        "cat": "ref.surcharge_rule TOLL-20260101",
    }
    labels = {
        "q": "Pallets",
        "l": "Length cm",
        "w": "Width cm",
        "h": "Height cm",
        "kg": "Actual weight kg",
        "cbm": "CBM_TO_KG",
        "div": "LDM_DIVISOR",
        "ldmkg": "LDM_TO_KG",
        "v75kg": "7.5 t truck: max kg",
        "v75ldm": "7.5 t truck: max ldm",
        "v12kg": "12 t truck: max kg",
        "v12ldm": "12 t truck: max ldm",
        "straight": "Straight-line km",
        "detour": "DETOUR_FACTOR",
        "rate": "12t rate EUR/km",
        "minp": "12t minimum price",
        "dpct": "Diesel floater %",
        "share": "Toll km share",
        "ct": "Toll ct/km",
        "vat": "VAT %",
        "ckm": "12t cost EUR/km",
        "cat": "Catalogue toll % (cost)",
    }
    for k, value in v.items():
        s.add(k, labels[k], value, src[k], value=value)
    c = s.cells
    # Python mirror of each formula (the HAND values)
    vol = (v["l"] * v["w"] * v["h"] / 1_000_000 * v["q"]).quantize(D("0.001"), ROUND_HALF_UP)
    ldm = (v["l"] * v["w"] / 10000 / v["div"] * v["q"]).quantize(D("0.01"), ROUND_HALF_UP)
    charge = math.ceil(max(v["kg"], vol * v["cbm"], ldm * v["ldmkg"]))
    vehicle = (
        "7.5t"
        if v["kg"] <= v["v75kg"] and ldm <= v["v75ldm"]
        else "12t"
        if v["kg"] <= v["v12kg"] and ldm <= v["v12ldm"]
        else "40t"
    )
    km = int((v["straight"] * v["detour"]).quantize(D("1"), ROUND_HALF_UP))
    base = max(r2(km * v["rate"]), v["minp"])
    diesel = r2(base * v["dpct"] / 100)
    toll_amount = r2(km * v["share"] * v["ct"] / 100)
    net = base + diesel + toll_amount
    vat_amount = r2(net * v["vat"] / 100)
    gross = net + vat_amount
    cf = r2(km * v["ckm"])
    cost_total = cf + r2(cf * v["dpct"] / 100) + r2(cf * v["cat"] / 100)
    margin = ((net - cost_total) / net * 100).quantize(D("0.1"), ROUND_HALF_UP)
    s.add(
        "vol",
        "Volume m3",
        f"=ROUND({c['l']}*{c['w']}*{c['h']}/1000000*{c['q']},3)",
        "step 3",
        engine=m.volume_m3,
    )
    s.add(
        "ldm",
        "Loading metres",
        f"=ROUND({c['l']}*{c['w']}/10000/{c['div']}*{c['q']},2)",
        "step 3",
        engine=m.ldm,
    )
    c = s.cells
    s.add(
        "charge",
        "Chargeable kg (whole kg, no 100 kg rounding outside groupage)",
        f"=ROUNDUP(MAX({c['kg']},{c['vol']}*{c['cbm']},{c['ldm']}*{c['ldmkg']}),0)",
        "step 3",
        engine=m.chargeable_kg,
    )
    s.add(
        "veh",
        "Vehicle = smallest truck that carries weight and ldm",
        f'=IF(AND({c["kg"]}<={c["v75kg"]},{c["ldm"]}<={c["v75ldm"]}),"7.5t",'
        f'IF(AND({c["kg"]}<={c["v12kg"]},{c["ldm"]}<={c["v12ldm"]}),"12t","40t"))',
        "step 4",
        engine=o.vehicle,
    )
    s.add(
        "km",
        "Road km = straight km x detour factor",
        f"=ROUND({c['straight']}*{c['detour']},0)",
        "step 5",
        engine=o.road_km,
    )
    c = s.cells
    s.add(
        "base",
        "Base freight = max(km x rate, minimum)",
        f"=MAX(ROUND({c['km']}*{c['rate']},2),{c['minp']})",
        "step 7",
        engine=lines["BASE_FREIGHT"],
    )
    c = s.cells
    s.add(
        "diesel",
        "Diesel = base x floater %",
        f"=ROUND({c['base']}*{c['dpct']}/100,2)",
        "step 10",
        engine=lines["DIESEL"],
    )
    s.add(
        "toll",
        "Toll = km x toll share x ct/km / 100",
        f"=ROUND({c['km']}*{c['share']}*{c['ct']}/100,2)",
        "step 11 (decision 73)",
        engine=lines["TOLL"],
    )
    c = s.cells
    s.add(
        "net", "Net total", f"={c['base']}+{c['diesel']}+{c['toll']}", "step 12", engine=o.net_total
    )
    c = s.cells
    s.add("vatv", "VAT", f"=ROUND({c['net']}*{c['vat']}/100,2)", "step 12", engine=o.vat)
    c = s.cells
    s.add("gross", "Gross", f"={c['net']}+{c['vatv']}", "step 12", engine=o.gross_total)
    s.add(
        "cf",
        "Cost freight = km x cost rate",
        f"=ROUND({c['km']}*{c['ckm']},2)",
        "step 13",
        engine=cost["FREIGHT"],
    )
    c = s.cells
    s.add(
        "ctot",
        "Cost total = freight + diesel % + catalogue toll %",
        f"={c['cf']}+ROUND({c['cf']}*{c['dpct']}/100,2)+ROUND({c['cf']}*{c['cat']}/100,2)",
        "step 13",
        engine=o.cost.total,
    )
    c = s.cells
    s.add(
        "margin",
        "Margin %",
        f"=ROUND(({c['net']}-{c['ctot']})/{c['net']}*100,1)",
        "step 14",
        engine=D(str(round(o.margin_pct, 1))),
    )
    hand = {
        "case_id": "REQ-0013",
        "option": "STANDARD",
        "request_status": "PRICED",
        "status": "SHOWN",
        "price_source": "TARIFF",
        "service_type": "FTL",
        "vehicle": vehicle,
        "zone": "7",
        "road_km": str(km),
        "chargeable_kg": str(charge),
        "history_scope": "",
        "history_verdict": "NO_HISTORY",
        "lines": f"BASE_FREIGHT={base}|DIESEL={diesel}|TOLL={toll_amount}",
        "net": str(net),
        "vat": str(vat_amount),
        "gross": str(gross),
        "margin_pct": str(margin),
        "decision_reasons": "",
        "warnings": "WAITING_TIME_NOT_QUOTED",
        "review_item": "",
        "source": "HAND",
        "source_note": "docs/acceptance/hand_checks.xlsx sheet REQ-0013 (no FTL history on the "
        "lane; margin 8 % floor met; gross below 5,000)",
    }
    return s, hand


def write_workbook(sheets: list[Sheet]) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    bold = Font(bold=True)
    calc = PatternFill("solid", fgColor="EEF3FB")
    for sheet in sheets:
        ws = wb.create_sheet(sheet.name)
        ws["A1"] = sheet.title
        ws["A1"].font = bold
        for col, text in enumerate(
            ["Step / input", "Value or formula", "Source", "Engine", "Check"], start=1
        ):
            ws.cell(3, col, text).font = bold
        for i, (label, content, source, engine) in enumerate(sheet.rows):
            row = i + 4
            ws.cell(row, 1, label)
            cell = ws.cell(row, 2, float(content) if isinstance(content, Decimal) else content)
            if isinstance(content, str) and content.startswith("="):
                cell.fill = calc
            ws.cell(row, 3, source)
            if engine is not None:
                ws.cell(row, 4, float(engine) if isinstance(engine, Decimal | int) else engine)
                if isinstance(engine, str):
                    ws.cell(row, 5, f'=IF(B{row}=D{row},"OK","DIFF")')
                else:
                    ws.cell(row, 5, f'=IF(ABS(B{row}-D{row})<0.005,"OK","DIFF")')
        ws.column_dimensions["A"].width = 58
        ws.column_dimensions["B"].width = 18
        ws.column_dimensions["C"].width = 70
        ws.column_dimensions["D"].width = 12
    wb.properties.created = datetime(2026, 11, 2)
    wb.properties.modified = datetime(2026, 11, 2)
    wb.properties.creator = ""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)


def build() -> dict:
    with connect(autocommit=True) as conn:
        s1 = groupage_sheet(conn, "REQ-0001", guest=False)
        s3 = groupage_sheet(conn, "REQ-0003", guest=True)
        s13, hand = ftl_sheet(conn)
    write_workbook([s1, s3, s13])
    return hand


def hand_rows() -> list[dict]:
    return [build()]


def main() -> int:
    hand = build()
    print(
        f"written {OUT.name}; REQ-0013 by hand: net {hand['net']}, gross {hand['gross']}, "
        f"margin {hand['margin_pct']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
