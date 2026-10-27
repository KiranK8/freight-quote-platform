"""Synthetic data: every shipment is priced with rules and price files valid on its date."""

import io
from collections import defaultdict
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from common.db import connect
from data_generator.common import money
from data_generator.model import valid_on

pytestmark = pytest.mark.db

# Rule tables the pricing needs -> key columns. On every shipment date every key must have
# exactly one valid row. The history rule is one rule as a whole (key: constant).
RULE_TABLES = {
    "ref.conversion_rule": "rule_code",
    "ref.service_type_rule": "service_type",
    "ref.zone_band": "tariff_id || '/' || zone",
    "ref.margin_policy": "service_type",
    "ref.history_rule": "'HISTORY'",
}
# Ground truth tables of dated price files -> key columns (same check)
PRICE_TABLES = {
    "surcharge_rules.csv": ["charge_code"],
    "ftl_rates.csv": ["vehicle", "km_from"],
    "part_load_rates.csv": ["km_from"],
    "cost_rates.csv": ["sub_id", "zone", "kg_from"],
    "ftl_costs.csv": ["vehicle", "km_from"],
    "cost_extras.csv": ["code"],
}


def _ship_dates(gt) -> list[date]:
    return sorted({date.fromisoformat(r["ship_date"]) for r in gt["shipments_clean.csv"]})


def _periods(rows) -> dict[str, list[tuple[date, date | None]]]:
    periods = defaultdict(list)
    for key, valid_from, valid_to in rows:
        periods[key].append((valid_from, valid_to))
    return periods


def _check_exactly_one(periods, days) -> list:
    problems = []
    for key, versions in sorted(periods.items()):
        for day in days:
            count = sum(valid_on(f, t, day) for f, t in versions)
            if count != 1:
                problems.append((key, day, count))
    return problems


def test_every_rule_has_exactly_one_valid_row_on_every_shipment_date(world, gt):
    days = _ship_dates(gt) + [world.cfg["example"]["request"]["pickup_date"]]
    with connect(autocommit=True) as conn:
        for table, key in RULE_TABLES.items():
            rows = conn.execute(f"SELECT {key}, valid_from, valid_to FROM {table}").fetchall()
            assert rows, table
            assert _check_exactly_one(_periods(rows), days) == [], table


def test_rule_versions_start_before_the_history(world):
    with connect(autocommit=True) as conn:
        for table in RULE_TABLES:
            first = conn.execute(f"SELECT min(valid_from) FROM {table}").fetchone()[0]
            assert first <= world.cfg["history"]["start"], table


def test_every_dated_price_table_has_exactly_one_version_on_every_shipment_date(gt):
    days = _ship_dates(gt)
    for name, keys in PRICE_TABLES.items():
        rows = [
            (
                "/".join(r[k] for k in keys),
                date.fromisoformat(r["valid_from"]),
                date.fromisoformat(r["valid_to"]) if r["valid_to"] else None,
            )
            for r in gt[name]
        ]
        assert _check_exactly_one(_periods(rows), days) == [], name


def test_every_shipment_uses_a_price_list_valid_on_its_date(gt):
    tariffs = {r["tariff_id"]: r for r in gt["tariffs.csv"]}
    for s in gt["shipments_clean.csv"]:
        day = date.fromisoformat(s["ship_date"])
        if s["service_type"] == "GROUPAGE":
            t = tariffs[s["tariff_id"]]
            start, end = date.fromisoformat(t["valid_from"]), date.fromisoformat(t["valid_to"])
            assert start <= day < end, (s["shipment_no"], s["tariff_id"], day)
    standard = sorted(
        (date.fromisoformat(t["valid_from"]), date.fromisoformat(t["valid_to"]))
        for t in tariffs.values()
        if t["owner"] == "STANDARD"
    )
    assert standard[0] == (date(2024, 11, 1), date(2026, 1, 1))
    assert standard[1] == (date(2026, 1, 1), date(2027, 1, 1))


def test_2025_files_say_valid_from_1_november_2024(raw):
    text = "gültig vom 01.11.2024 bis 31.12.2025"
    wb = load_workbook(io.BytesIO(raw["tariffs/standard_groupage.xlsx"]))
    assert wb["Tarif 2025"]["A5"].value == text
    assert wb["Tarif 2026"]["A5"].value == "gültig vom 01.01.2026 bis 31.12.2026"
    for path, sheet, cell in [
        ("surcharges/surcharge_catalogue.xlsx", "Zuschläge 2025", "A2"),
        ("rates/ftl_part_load.xlsx", "FTL 2025", "A2"),
        ("rates/ftl_part_load.xlsx", "Teilladung 2025", "A2"),
        ("costs/subcontractor_costs.xlsx", "SUB1 Stückgut 2025", "A1"),
    ]:
        value = load_workbook(io.BytesIO(raw[path]))[sheet][cell].value
        assert text in value, (path, sheet, value)


def test_express_is_35_percent_of_the_net_freight(gt):
    express = [s for s in gt["shipments_clean.csv"] if "EXPRESS=" in s["extras"]]
    assert express
    for s in express:
        amount = Decimal(s["extras"].split("EXPRESS=")[1].split("|")[0])
        assert amount == money(Decimal(s["net_freight"]) * Decimal("0.35")), s["shipment_no"]


def test_subcontractor_is_chosen_by_the_delivery_area(world):
    by_area = {a: s.sub_id for s in world.book.subcontractors for a in s.areas}
    for s in world.shipments:
        assert s.result.sub_id == by_area[s.to_plz[0]], s.shipment_no
