"""Synthetic data: the worked example, the example lane, price noise, planted issues."""

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

import numpy as np
import pytest
from synthetic_readers import de_decimal, parse_date, read_csv, read_fixed_width

from data_generator.ground_truth import example_request
from data_generator.pricing_reference import price

pytestmark = pytest.mark.db

EXAMPLE = {
    "zone": "7",
    "road_km": "764",
    "chargeable_kg": "2400",
    "service_type": "GROUPAGE",
    "contract_id": "RV-2026-4711",
    "tariff_id": "STD-2026",
    "base_freight": "379.20",
    "discount": "-30.34",
    "net_base_freight": "348.86",
    "diesel_pct": "11.50",
    "diesel": "40.12",
    "toll": "33.14",
    "extra_avis": "15.00",
    "extra_tail_lift_delivery": "25.00",
    "extra_pallet_exchange": "18.00",
    "insurance": "18.00",
    "net_total": "498.12",
    "vat": "94.64",
    "gross_total": "592.76",
    "cost_total": "393.37",
    "margin_pct": "21.0",
    "net_base_per_100kg": "14.54",
    "history_n": "14",
    "history_p10": "13.90",
    "history_median": "14.60",
    "history_p90": "15.40",
    "history_verdict": "WITHIN",
}
LANE_RATES = ["13.70", "13.90", "13.90", "14.10", "14.30", "14.50", "14.60",
              "14.60", "14.80", "15.00", "15.20", "15.40", "15.40", "15.60"]  # fmt: skip


# --- the worked example --------------------------------------------------------------------


def test_example_expected_file_has_the_agreed_values(gt):
    values = {r["item"]: r["value"] for r in gt["example_expected.csv"]}
    assert {k: values[k] for k in EXAMPLE} == EXAMPLE


def test_reference_pricer_gives_the_example_values(world):
    req, zres = example_request(world)
    res = price(world.book, req)
    assert (zres.zone, zres.km, res.chargeable_kg) == (7, 764, 2400)
    assert res.base_freight == Decimal("379.20")
    assert res.net_total == Decimal("498.12")
    assert res.cost_total == Decimal("393.37")
    assert res.margin_pct == Decimal("21.0")


# --- the example lane ---------------------------------------------------------------------------


def _lane(world):
    return [s for s in world.shipments if s.is_example_lane]


def test_example_lane_has_14_shipments_with_the_fixed_prices(world):
    lane = _lane(world)
    assert len(lane) == 14
    assert sorted(s.result.net_per_100kg for s in lane) == [Decimal(v) for v in LANE_RATES]
    for s in lane:
        assert s.customer_no == "4711" and s.service_type == "GROUPAGE"
        assert s.from_plz[:2] == "20" and s.to_plz[:2] == "80"
        assert 2000 < s.result.chargeable_kg <= 2500
        assert date(2025, 11, 10) <= s.ship_date <= date(2026, 10, 31)
        assert not s.odd_price and not s.planted


def test_example_lane_percentiles_match_numpy_linear_method(world):
    """numpy's linear method is the same as PostgreSQL percentile_cont."""
    values = [float(s.result.net_per_100kg) for s in _lane(world)]
    p10, median, p90 = np.percentile(values, [10, 50, 90], method="linear")
    assert (round(p10, 2), round(median, 2), round(p90, 2)) == (13.90, 14.60, 15.40)


def test_no_other_4711_shipment_on_the_example_lane_in_the_window(world):
    others = [
        s for s in world.shipments
        if s.customer_no == "4711" and not s.is_example_lane and s.service_type == "GROUPAGE"
        and s.from_plz[:2] == "20" and s.to_plz[:2] == "80"
        and 2000 < s.result.chargeable_kg <= 2500 and s.ship_date >= date(2025, 11, 1)
    ]  # fmt: skip
    assert others == []


def test_lane_history_expected_matches_a_numpy_recalculation(world, gt):
    """Same rule as the data pipeline (decisions 63, 71), recalculated independently with
    numpy: clean shipments only, no per-shipment prices; in groups of 10 or more, values more
    than 3 x MAD and more than 15 % from the median are removed."""
    from data_generator.ground_truth import band_of

    groups = defaultdict(list)
    window = (date(2025, 11, 1), date(2026, 11, 1))
    for s in world.shipments:
        if s.odd_price or s.planted or not window[0] <= s.ship_date < window[1]:
            continue
        if s.service_type == "GROUPAGE" and s.result.chargeable_kg <= 100:
            continue
        band = band_of(world, s.service_type, s.result.chargeable_kg, s.ldm)
        key = (s.from_plz[:2], s.to_plz[:2], s.service_type, band)
        value = (float(s.result.net_freight / s.road_km) if s.service_type == "FTL"
                 else float(s.result.net_per_100kg))  # fmt: skip
        groups[("CUSTOMER", s.customer_no, *key)].append(round(value, 2))
        groups[("ALL", "", *key)].append(round(value, 2))
    rows = gt["lane_history_expected.csv"]
    assert rows
    for r in rows:
        key = (r["scope"], r["customer_no"], r["from_plz2"], r["to_plz2"], r["service_type"],
               r["band_code"])  # fmt: skip
        values = np.array(groups[key])
        median = np.percentile(values, 50, method="linear")
        mad = np.percentile(np.abs(values - median), 50, method="linear")
        if len(values) >= 10 and mad > 0:
            far = (np.abs(values - median) > 3 * mad + 1e-9) & (
                np.abs(values - median) > 0.15 * median + 1e-9
            )
            values = values[~far]
        assert len(values) == int(r["n"]) >= 5
        p = np.percentile(values, [10, 50, 90], method="linear")
        expected = [Decimal(r["p10"]), Decimal(r["median"]), Decimal(r["p90"])]
        assert all(
            abs(Decimal(str(round(x, 6))) - e) <= Decimal("0.005")
            for x, e in zip(p, expected, strict=True)
        )


# --- price noise -------------------------------------------------------------------------------


def test_normal_shipments_are_within_6_percent_of_the_price_list(world):
    for s in world.shipments:
        if s.odd_price or s.is_example_lane:
            continue
        limit = s.list_base * Decimal("0.06") + Decimal("0.01")
        assert abs(s.result.base_freight - s.list_base) <= limit, s.shipment_no


def test_odd_prices_are_about_one_percent_and_clearly_off(world):
    odd = [s for s in world.shipments if s.odd_price]
    assert 0.008 <= len(odd) / len(world.shipments) <= 0.012
    assert set(Counter(s.odd_price for s in odd)) == {"HALF", "DOUBLE", "WRONG_ZONE"}
    for s in odd:
        assert abs(s.result.base_freight - s.list_base) > s.list_base * Decimal("0.06")


# --- planted issues --------------------------------------------------------------------------


def _planted(world):
    by_location = defaultdict(list)
    for p in world.planted:
        by_location[(p.file, p.location)].append(p)
    return by_location


def test_every_planted_issue_type_is_present(world):
    counts = Counter(p.issue_type for p in world.planted)
    planted = world.cfg["shipments"]["planted"]
    assert counts["DUPLICATE_SHIPMENT"] == planted["duplicate"]
    assert counts["WEIGHT_X10"] == planted["weight_x10"]
    assert counts["ZERO_WEIGHT"] == planted["zero_weight"]
    assert counts["UNKNOWN_POSTCODE"] == planted["unknown_postcode"]
    assert counts["UNKNOWN_CHARGE"] == planted["unknown_charge"]
    assert counts["EXCEL_SERIAL_DATE"] == planted["excel_date"]
    assert counts["MISSING_LDM"] == planted["missing_ldm"]
    assert counts["NEGATIVE_EXTRA"] == planted["negative_extra"]
    # shipments: 15 rows; customers: the two customers in 0xxxx postcodes
    assert counts["LOST_LEADING_ZERO"] == planted["lost_leading_zero"] + 2
    for kind in ["DUPLICATE_ROW", "TRAILING_SPACE", "COUNTRY_PREFIX", "CUSTOMER_NO_TYPO",
                 "VALIDITY_YEAR_ONLY", "DISCOUNT_IN_TABLE", "BRACKET_GAP", "PRICE_ON_REQUEST",
                 "OVERLAPPING_VALIDITY"]:  # fmt: skip
        assert counts[kind] == 1, kind
    invoice = sum(v for k, v in counts.items() if k.startswith("INVOICE_"))
    assert 0.03 <= invoice / len(world.invoices) <= 0.05


def _shipment_rows(raw):
    for path in sorted(p for p in raw if p.startswith("shipments/")):
        if path.endswith(".txt"):
            for line, r in enumerate(read_fixed_width(raw[path]), start=2):
                yield path, line, True, {
                    "no": r["SENDNR"], "date": r["DATUM"], "from": r["VONPLZ"],
                    "to": r["NACHPLZ"], "kg": r["KG"], "ldm": r["LDM"], "base": r["FRACHT"],
                    "extras": r["NEBENKOSTEN"],
                }  # fmt: skip
        else:
            for line, r in enumerate(read_csv(raw[path]), start=2):
                yield path, line, False, {
                    "no": r["Sendungsnr"], "date": r["Versanddatum"], "from": r["PLZ_Abgang"],
                    "to": r["PLZ_Empfang"], "kg": r["Gewicht_kg"], "ldm": r["Lademeter"],
                    "base": r["Grundfracht"], "extras": r["Nebenleistungen"],
                }  # fmt: skip


def test_every_deviation_in_the_shipment_files_is_logged(world, raw):
    """Read the files back and compare each row with the clean shipment."""
    clean = {s.shipment_no: s for s in world.shipments}
    logged = _planted(world)
    seen = set()
    unlogged = []
    for path, line, _old, r in _shipment_rows(raw):
        s = clean[r["no"]]
        here = {
            p.issue_type
            for (f, loc), ps in logged.items()
            for p in ps
            if f == path and (loc == f"line {line}" or loc.startswith(f"line {line},"))
        }
        if r["no"] in seen:
            if "DUPLICATE_SHIPMENT" not in here:
                unlogged.append((path, line, "duplicate"))
            continue
        seen.add(r["no"])
        checks = {
            "date": parse_date(r["date"]) == s.ship_date,
            "from": r["from"] == s.from_plz,
            "to": r["to"] == s.to_plz,
            "kg": r["kg"] == str(s.actual_kg),
            "ldm": r["ldm"] != "" and de_decimal(r["ldm"]) == s.ldm,
            "base": de_decimal(r["base"]) == s.result.base_freight,
            "extras": "-" not in r["extras"] and "Messe" not in r["extras"],
        }
        for field, ok in checks.items():
            if not ok and not here:
                unlogged.append((path, line, field))
        if s.odd_price and not any(t.startswith("ODD_PRICE_") for t in here):
            unlogged.append((path, line, "odd price"))
    assert unlogged == []
    assert seen == set(clean)


def test_every_logged_shipment_issue_is_really_in_the_file(world, raw):
    rows = {(path, line): r for path, line, _, r in _shipment_rows(raw)}
    for p in world.planted:
        if not p.file.startswith("shipments/") or p.issue_type == "DUPLICATE_SHIPMENT":
            continue
        line = int(p.location.split(",")[0].removeprefix("line "))
        r = rows[(p.file, line)]
        text = " ".join(r.values())
        original = p.original_value
        if p.issue_type == "NEGATIVE_EXTRA":
            assert "-" in r["extras"], p
        elif p.issue_type == "MISSING_LDM":
            assert r["ldm"] == "", p
        elif p.issue_type.startswith("ODD_PRICE_"):
            assert r["base"].replace(".", "") == original, p
        else:
            assert original in text, p


def test_every_invoice_deviation_is_logged(world, raw):
    clean = {s.shipment_no: s.result.net_total for s in world.shipments}
    logged = {(p.file, p.location) for p in world.planted if p.issue_type.startswith("INVOICE_")}
    for path in sorted(p for p in raw if p.startswith("invoices/")):
        for line, r in enumerate(read_csv(raw[path]), start=2):
            net = de_decimal(r["Netto"])
            vat, gross = de_decimal(r["MwSt"]), de_decimal(r["Brutto"])
            assert net + vat == gross
            if net != clean[r["Sendungsnr"]]:
                assert (path, f"line {line}, column Netto") in logged, (path, line)


def test_customer_file_deviations_are_logged(world, raw):
    truth = {c.customer_no: c for c in world.customers}
    logged = {(p.file, p.location.split(",")[0]) for p in world.planted}
    seen = set()
    for line, r in enumerate(read_csv(raw["customers/customers_erp.csv"]), start=2):
        c = truth[r["Kundennummer"]]
        ok = r["PLZ"] == c.plz and r["Firma"] == c.name and r["Kundennummer"] not in seen
        seen.add(r["Kundennummer"])
        if not ok:
            assert ("customers/customers_erp.csv", f"line {line}") in logged, line


def test_planted_issues_file_lists_every_issue(world, gt):
    assert len(gt["planted_issues.csv"]) == len(world.planted)
    assert {r["issue_type"] for r in gt["planted_issues.csv"]} == {
        p.issue_type for p in world.planted
    }
