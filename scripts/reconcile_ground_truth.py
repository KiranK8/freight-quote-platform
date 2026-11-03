"""Reconcile the pipeline's results with the ground truth of the synthetic data.

Compares ref and silver with data/ground_truth (written by data_generator) and writes
docs/reports/phase-06-reconciliation.md:
  - reference data: match rate per table and field (amounts within 0.01 EUR)
  - shipments: rows exactly right, rows wrong but flagged, rows silently wrong
  - planted issues: caught (flagged or in review) per issue type, with the missed ones
  - false alarms: rows flagged although the source row had no issue
  - invoices: differences found vs planted, with the reason guess
  - price history vs lane_history_expected, and the 4711 example row
Targets (decision 67): reference data 100 %, shipments >= 99.5 %, planted issues >= 95 %
per type, false alarms <= 0.5 %. Exit code 1 if a target is missed.

Connects as the admin user (reads every schema). Usage: python scripts/reconcile_ground_truth.py
"""

from __future__ import annotations

import csv
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # make "common" importable when run as a script

from common.db import DatabaseUnavailable, connect  # noqa: E402

GT_DIR = PROJECT_ROOT / "data" / "ground_truth"
REPORT = PROJECT_ROOT / "docs" / "reports" / "phase-06-reconciliation.md"
CENT = Decimal("0.01")
TARGET_REFERENCE = Decimal("100")
TARGET_SHIPMENTS = Decimal("99.5")
TARGET_PLANTED = Decimal("95")
TARGET_FALSE_ALARMS = Decimal("0.5")

# --- value comparison ---------------------------------------------------------------------


def dec(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def same_amount(gt, db, tolerance: Decimal = CENT) -> bool:
    a, b = dec(gt), dec(db)
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= tolerance


def same_exact_number(gt, db) -> bool:
    return same_amount(gt, db, Decimal("0.00001"))


def text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, list):
        return "|".join(str(v) for v in value)
    return str(value).strip()


def same_text(gt, db) -> bool:
    return text(gt) == text(db)


TRANSLIT = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}


def plain(value) -> str:
    t = text(value).lower()
    for a, b in TRANSLIT.items():
        t = t.replace(a, b)
    return t


def same_plain(gt, db) -> bool:
    return plain(gt) == plain(db)


def norm_name(value) -> str:
    """Python twin of the dbt macro normalize_name."""
    t = plain(value)
    t = re.sub(r"g\.\s*m\.\s*b\.\s*h\.?", "gmbh", t)
    t = re.sub(r"e\.\s*k\.?", "ek", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    t = re.sub(r"\b(gmbh|co|kg|ag|ek)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def same_name(gt, db) -> bool:
    return norm_name(gt) == norm_name(db)


# --- table comparison --------------------------------------------------------------------


@dataclass
class TableResult:
    name: str
    expected: int = 0
    found: int = 0
    rows_ok: int = 0
    field_errors: Counter = field(default_factory=Counter)
    fields: int = 0
    examples: list[str] = field(default_factory=list)

    @property
    def rate(self) -> Decimal:
        return pct(self.rows_ok, self.expected)


def pct(part: int, whole: int) -> Decimal:
    return (Decimal(100) * part / whole).quantize(Decimal("0.01")) if whole else Decimal(100)


def compare(
    name: str, expected: dict, actual: dict, fields: dict[str, tuple[str, Callable]]
) -> TableResult:
    """expected / actual: key -> row dict. fields: GT column -> (DB column, comparator)."""
    result = TableResult(name, expected=len(expected), fields=len(fields))
    for key, gt in expected.items():
        db = actual.get(key)
        if db is None:
            result.field_errors["(row missing)"] += 1
            if len(result.examples) < 5:
                result.examples.append(f"missing {key}")
            continue
        result.found += 1
        wrong = [f for f, (col, same) in fields.items() if not same(gt.get(f), db.get(col))]
        for f in wrong:
            result.field_errors[f] += 1
            if len(result.examples) < 5:
                result.examples.append(
                    f"{key}: {f} expected {gt.get(f)!r}, got {db.get(fields[f][0])!r}"
                )
        if not wrong:
            result.rows_ok += 1
    extra = set(actual) - set(expected)
    if extra:
        result.field_errors["(unexpected row)"] += len(extra)
        result.examples.extend(f"unexpected {k}" for k in sorted(extra, key=str)[:3])
    return result


def read_gt(name: str) -> list[dict[str, str]]:
    with (GT_DIR / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def rows(conn, query: str, params=()) -> list[dict]:
    cur = conn.execute(query, params)
    names = [d.name for d in cur.description]
    return [dict(zip(names, r, strict=True)) for r in cur.fetchall()]


def d(value: str) -> date | None:
    return date.fromisoformat(value) if value else None


# --- reference data ---------------------------------------------------------------------


def reference_results(conn) -> list[TableResult]:
    out = []
    gt = {r["customer_no"]: r for r in read_gt("customers.csv")}
    db = {r["customer_no"]: r for r in rows(conn, "SELECT * FROM ref.customer WHERE is_current")}
    out.append(
        compare(
            "customer",
            gt,
            db,
            {
                "name": ("name", same_name),
                "legal_form": ("legal_form", same_plain),
                "street": ("street", same_plain),
                "plz": ("plz", same_text),
                "city": ("city", same_plain),
                "customer_group": ("customer_group", same_text),
                "payment_terms_days": ("payment_terms_days", same_text),
                "credit_limit_eur": ("credit_limit", same_amount),
                "status": ("status", same_text),
                "in_erp_file": ("in_erp_file", same_text),
                "in_legacy_file": ("in_legacy_file", same_text),
            },
        )
    )
    gt_contacts = {k: v for k, v in gt.items() if v["in_erp_file"] == "true"}
    db = {r["customer_no"]: r for r in rows(conn, "SELECT * FROM ref.customer_contact")}
    out.append(
        compare(
            "customer_contact",
            gt_contacts,
            db,
            {
                "contact_person": ("contact_name", same_text),
                "email": ("email", same_text),
                "phone": ("phone", same_text),
            },
        )
    )

    in_files = {
        r["name"]
        for r in rows(
            conn,
            """
        SELECT DISTINCT btrim(customer) AS name FROM bronze.raw_shipment_history
        UNION SELECT DISTINCT btrim(value2_text) FROM bronze.extracted_contract_term
              WHERE term = 'CUSTOMER'
        UNION SELECT DISTINCT btrim(name) FROM bronze.raw_customer""",
        )
    }
    gt_alias = {r["alias"]: r for r in read_gt("customer_aliases.csv") if r["alias"] in in_files}
    db = {r["alias"]: r for r in rows(conn, "SELECT * FROM ref.customer_alias")}
    out.append(
        compare(
            "customer_alias (names found in files)",
            gt_alias,
            db,
            {"customer_no": ("customer_no", same_text)},
        )
    )

    gt = {r["contract_id"]: r for r in read_gt("contracts.csv")}
    db = {r["contract_id"]: r for r in rows(conn, "SELECT * FROM ref.customer_contract")}
    out.append(
        compare(
            "customer_contract",
            gt,
            db,
            {
                "customer_no": ("customer_no", same_text),
                "valid_from": ("valid_from", same_text),
                "valid_to": ("valid_to", same_text),
                "price_basis": ("price_basis", same_text),
                "tariff_ref": ("tariff_ref", same_text),
                "discount_pct": ("discount_pct", same_exact_number),
                "diesel_mode": ("diesel_mode", same_text),
                "diesel_fixed_pct": ("diesel_fixed_pct", same_exact_number),
                "toll_mode": ("toll_mode", same_text),
                "toll_value": ("toll_value", same_exact_number),
                "payment_terms_days": ("payment_terms_days", same_text),
            },
        )
    )

    gt_tariffs = read_gt("tariffs.csv")
    by_id = {t["tariff_id"]: t for t in gt_tariffs}
    gt = {(t["tariff_ref"], d(t["valid_from"])): t for t in gt_tariffs}
    db = {(r["tariff_ref"], r["valid_from"]): r for r in rows(conn, "SELECT * FROM ref.tariff")}
    out.append(
        compare(
            "tariff",
            gt,
            db,
            {
                "owner": ("owner", same_text),
                "owner_ref": ("owner_ref", same_text),
                "valid_to": ("valid_to", same_text),
                "minimum_charge": ("minimum_charge", same_amount),
            },
        )
    )
    gt = {}
    for r in read_gt("tariff_lines.csv"):
        t = by_id[r["tariff_id"]]
        gt[(t["tariff_ref"], d(t["valid_from"]), int(r["zone"]), int(r["kg_from"]))] = r
    db = {
        (r["tariff_ref"], r["valid_from"], r["zone"], r["kg_from"]): r
        for r in rows(
            conn,
            """
        SELECT t.tariff_ref, t.valid_from, l.*
        FROM ref.tariff_line AS l JOIN ref.tariff AS t USING (tariff_id)""",
        )
    }
    out.append(
        compare(
            "tariff_line",
            gt,
            db,
            {
                "kg_to": ("kg_to", same_text),
                "unit": ("unit", same_text),
                "price": ("price", same_amount),
                "on_request": ("on_request", same_text),
            },
        )
    )

    gt = {
        (d(r["valid_from"]), r["vehicle"], int(r["km_from"])): r for r in read_gt("ftl_rates.csv")
    }
    db = {
        (r["valid_from"], r["vehicle"], r["km_from"]): r
        for r in rows(conn, "SELECT * FROM ref.ftl_rate")
    }
    out.append(
        compare(
            "ftl_rate",
            gt,
            db,
            {
                "km_to": ("km_to", same_text),
                "price_per_km": ("price_per_km", same_amount),
                "min_price": ("min_price", same_amount),
                "valid_to": ("valid_to", same_text),
            },
        )
    )
    gt = {(d(r["valid_from"]), int(r["km_from"])): r for r in read_gt("part_load_rates.csv")}
    db = {
        (r["valid_from"], r["km_from"]): r for r in rows(conn, "SELECT * FROM ref.part_load_rate")
    }
    out.append(
        compare(
            "part_load_rate",
            gt,
            db,
            {
                "km_to": ("km_to", same_text),
                "price_per_ldm": ("price_per_ldm", same_amount),
                "valid_to": ("valid_to", same_text),
            },
        )
    )

    methods = {
        "PCT_NET_FREIGHT": "PERCENT_OF_BASE",
        "PER_SHIPMENT": "PER_SHIPMENT",
        "PER_STOP": "PER_SHIPMENT",
        "PER_PALLET": "PER_UNIT",
        "PER_100KG": "PER_100KG",
        "PCT_GOODS_VALUE": "PERCENT_OF_GOODS_VALUE",
        "PER_STARTED_HOUR": "PER_HOUR",
    }
    gt = {}
    for r in read_gt("surcharge_rules.csv"):
        r = dict(r, calc_method=methods[r["calc_method"]])
        gt[(r["charge_code"], d(r["valid_from"]))] = r
    db = {}
    for r in rows(
        conn, "SELECT *, trigger ->> 'free_minutes' AS free_minutes FROM ref.surcharge_rule"
    ):
        db[(r["charge_code"], r["valid_from"])] = r
    out.append(
        compare(
            "surcharge_rule",
            gt,
            db,
            {
                "valid_to": ("valid_to", same_text),
                "value": ("value", same_exact_number),
                "calc_method": ("calc_method", same_text),
                "minimum": ("min_amount", same_amount),
                "free_minutes": ("free_minutes", same_text),
            },
        )
    )

    gt = {r["month"]: r for r in read_gt("diesel_index.csv")}
    db = {r["month"].strftime("%Y-%m"): r for r in rows(conn, "SELECT * FROM ref.diesel_index")}
    out.append(
        compare("diesel_index", gt, db, {"price_eur_per_l": ("price_eur_per_l", same_exact_number)})
    )
    gt = {Decimal(r["price_from_incl"]): r for r in read_gt("floater_bands.csv")}
    db = {r["price_from"]: r for r in rows(conn, "SELECT * FROM ref.diesel_floater_band")}
    out.append(
        compare(
            "diesel_floater_band",
            gt,
            db,
            {
                "price_to_excl": ("price_to", same_exact_number),
                "surcharge_pct": ("surcharge_pct", same_exact_number),
            },
        )
    )
    # one table per year (2026, 2027): the start date belongs to the key, otherwise the
    # row order of the query decides which year is compared
    gt = {
        (d(r["valid_from"]), r["weight_class"], r["axles"], int(r["co2_class"])): r
        for r in read_gt("toll_rates.csv")
    }
    db = {
        (r["valid_from"], r["weight_class"], r["axles"], r["co2_class"]): r
        for r in rows(conn, "SELECT * FROM ref.toll_rate")
    }
    out.append(
        compare(
            "toll_rate",
            gt,
            db,
            {
                "ct_per_km": ("ct_per_km", same_exact_number),
                "valid_from": ("valid_from", same_text),
                "valid_to": ("valid_to", same_text),
            },
        )
    )
    gt = {r["sub_id"]: r for r in read_gt("subcontractors.csv")}
    db = {r["sub_id"]: r for r in rows(conn, "SELECT * FROM ref.subcontractor")}
    out.append(
        compare(
            "subcontractor", gt, db, {"name": ("name", same_text), "areas": ("areas", same_text)}
        )
    )
    gt = {
        (r["sub_id"], d(r["valid_from"]), int(r["zone"]), int(r["kg_from"])): r
        for r in read_gt("cost_rates.csv")
    }
    db = {
        (r["sub_id"], r["valid_from"], r["zone"], r["kg_from"]): r
        for r in rows(conn, "SELECT * FROM ref.cost_rate WHERE service_type = 'GROUPAGE'")
    }
    out.append(
        compare(
            "cost_rate (groupage)",
            gt,
            db,
            {
                "kg_to": ("kg_to", same_text),
                "unit": ("unit", same_text),
                "cost": ("cost", same_amount),
                "valid_to": ("valid_to", same_text),
            },
        )
    )
    gt = {
        (d(r["valid_from"]), r["vehicle"], int(r["km_from"])): r for r in read_gt("ftl_costs.csv")
    }
    db = {
        (r["valid_from"], r["vehicle"], r["km_from"]): r
        for r in rows(conn, "SELECT * FROM ref.cost_rate WHERE service_type = 'FTL'")
    }
    out.append(
        compare(
            "cost_rate (FTL)",
            gt,
            db,
            {
                "km_to": ("km_to", same_text),
                "cost_per_km": ("cost", same_amount),
                "valid_to": ("valid_to", same_text),
            },
        )
    )
    codes = {
        "TAIL_LIFT": ["TAIL_LIFT_PICKUP", "TAIL_LIFT_DELIVERY"],
        "INSURANCE_PCT": ["INSURANCE"],
    }
    gt = {}
    for r in read_gt("cost_extras.csv"):
        for code in codes.get(r["code"], [r["code"]]):
            gt[(code, d(r["valid_from"]))] = r
    db = {
        (r["charge_code"], r["valid_from"]): r for r in rows(conn, "SELECT * FROM ref.cost_extra")
    }
    out.append(
        compare(
            "cost_extra",
            gt,
            db,
            {
                "value": ("value", same_exact_number),
                "valid_to": ("valid_to", same_text),
            },
        )
    )
    return out


# --- shipments -------------------------------------------------------------------------------

SHIPMENT_FIELDS = {
    "ship_date": ("ship_date", same_text),
    "customer_no": ("customer_no", same_text),
    "from_plz": ("from_plz", same_text),
    "to_plz": ("to_plz", same_text),
    "zone": ("zone", same_text),
    "service_type": ("service_type", same_text),
    "service_level": ("service_level", same_text),
    "packaging": ("packaging", same_text),
    "pallets": ("pallets", same_text),
    "actual_kg": ("actual_kg", same_exact_number),
    "volume_m3": ("volume_m3", same_exact_number),
    "ldm": ("ldm", same_exact_number),
    "chargeable_kg": ("chargeable_kg", same_text),
    "base_freight": ("base_freight", same_amount),
    "discount": ("discount", same_amount),
    "net_freight": ("net_freight", same_amount),
    "diesel": ("diesel", same_amount),
    "toll": ("toll", same_amount),
    "extras_total": ("extras_known", same_amount),
    "insurance": ("insurance", same_amount),
    "net_total": ("net_total", same_amount),
    "cost_total": ("cost", same_amount),
}


@dataclass
class ShipmentResult:
    total: int
    exact: int
    flagged_wrong: int
    silent_wrong: list[str]
    field_errors: Counter

    @property
    def handled_rate(self) -> Decimal:
        return pct(self.exact + self.flagged_wrong, self.total)


def shipment_result(conn) -> ShipmentResult:
    gt = {r["shipment_no"]: r for r in read_gt("shipments_clean.csv")}
    db = {
        r["shipment_no"]: r
        for r in rows(
            conn,
            """
        SELECT s.*, coalesce(x.known, 0) AS extras_known
        FROM silver.shipment AS s
        LEFT JOIN (SELECT shipment_no, sum(amount) AS known FROM silver.shipment_extra
                   WHERE charge_code IS NOT NULL AND is_counted GROUP BY 1) AS x USING (shipment_no)
        WHERE s.is_counted""",
        )
    }
    priced = {
        r["shipment_no"]: r["dq_status"]
        for r in rows(conn, "SELECT shipment_no, dq_status FROM silver.shipment_priced")
    }
    exact = flagged = 0
    silent: list[str] = []
    errors: Counter = Counter()
    for no, g in gt.items():
        s = db.get(no)
        if s is None:
            silent.append(f"{no}: missing")
            continue
        wrong = [f for f, (col, same) in SHIPMENT_FIELDS.items() if not same(g.get(f), s.get(col))]
        errors.update(wrong)
        if not wrong:
            exact += 1
        elif priced.get(no, s["dq_status"]) != "OK":
            flagged += 1
        else:
            silent.append(f"{no}: {', '.join(wrong)}")
    return ShipmentResult(len(gt), exact, flagged, silent, errors)


# --- planted issues -------------------------------------------------------------------------


def line_of(location: str) -> int | None:
    m = re.match(r"line (\d+)", location)
    return int(m.group(1)) if m else None


def planted_results(conn) -> tuple[dict[str, list[int]], list[str], dict[str, set]]:
    """issue type -> [caught, total], missed descriptions, flagged keys per entity."""
    planted = read_gt("planted_issues.csv")
    customers = {
        (r["source_file"], r["row_number"]): r
        for r in rows(conn, "SELECT * FROM silver.customer_source")
    }
    shipments = {
        (r["source_file"], r["source_row"]): r for r in rows(conn, "SELECT * FROM silver.shipment")
    }
    priced = {
        r["shipment_no"]: r
        for r in rows(conn, "SELECT shipment_no, dq_reasons FROM silver.shipment_priced")
    }
    extras = defaultdict(set)
    for r in rows(conn, "SELECT shipment_no, dq_reasons FROM silver.shipment_extra"):
        extras[r["shipment_no"]].update(r["dq_reasons"])
    contracts = {r["source_file"]: r for r in rows(conn, "SELECT * FROM silver.contract")}
    tariffs = rows(conn, "SELECT source_file, dq_reasons FROM silver.tariff")
    lines = rows(
        conn,
        "SELECT source_file, sheet, source_ref, on_request, dq_reasons FROM silver.tariff_line",
    )
    invoices = {
        (r["source_file"], r["source_row"]): r
        for r in rows(conn, "SELECT * FROM silver.invoice_check")
    }
    in_review = {
        (r["entity"], r["entity_id"], r["reason_code"])
        for r in rows(conn, "SELECT entity, entity_id, reason_code FROM ops.review_queue")
    }

    shipment_checks = {
        "DUPLICATE_SHIPMENT": lambda s: s["is_duplicate"],
        "WEIGHT_X10": lambda s: "WEIGHT_IMPLAUSIBLE" in s["dq_reasons"],
        "ZERO_WEIGHT": lambda s: "WEIGHT_ZERO" in s["dq_reasons"],
        "UNKNOWN_POSTCODE": lambda s: any(r.endswith("PLZ_UNKNOWN") for r in s["dq_reasons"]),
        "LOST_LEADING_ZERO": lambda s: any(
            r.endswith("PLZ_LEADING_ZERO_ADDED") for r in s["dq_reasons"]
        ),
        "EXCEL_SERIAL_DATE": lambda s: "DATE_EXCEL_SERIAL_CONVERTED" in s["dq_reasons"],
        "MISSING_LDM": lambda s: "LDM_RECALCULATED" in s["dq_reasons"],
        "UNKNOWN_CHARGE": lambda s: "CHARGE_UNKNOWN" in extras[s["shipment_no"]],
        "NEGATIVE_EXTRA": lambda s: "NEGATIVE_AMOUNT_SIGN_CORRECTED" in extras[s["shipment_no"]],
    }
    customer_checks = {
        "LOST_LEADING_ZERO": "PLZ_LEADING_ZERO_ADDED",
        "TRAILING_SPACE": "NAME_SPACES_TRIMMED",
        "DUPLICATE_ROW": "DUPLICATE_ROW",
        "COUNTRY_PREFIX": "PLZ_COUNTRY_PREFIX_REMOVED",
    }
    contract_checks = {
        "CUSTOMER_NO_TYPO": "CUSTOMER_NO_MISMATCH",
        "VALIDITY_YEAR_ONLY": "VALIDITY_YEAR_ONLY",
        "DISCOUNT_IN_TABLE": "DISCOUNT_FROM_TABLE",
    }

    stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    missed: list[str] = []
    flagged: dict[str, set] = defaultdict(set)
    for p in planted:
        f, kind, loc = p["file"], p["issue_type"], p["location"]
        line = line_of(loc)
        caught = False
        if "/customers/" in f:
            row = customers.get((f, line - 1))
            caught = bool(row) and customer_checks[kind] in row["dq_reasons"]
            flagged["customer_source"].add((f, line - 1))
        elif "/contracts/" in f:
            row = contracts.get(f)
            caught = bool(row) and contract_checks[kind] in row["dq_reasons"]
            flagged["contract"].add(f)
        elif "/tariffs/" in f:
            sheet, cell = re.match(r"sheet (.+), cell (\w+)", loc).groups()
            if kind == "OVERLAPPING_VALIDITY":
                caught = any(
                    t["source_file"] == f and "VALIDITY_OVERLAP_ADJUSTED" in t["dq_reasons"]
                    for t in tariffs
                )
            elif kind == "BRACKET_GAP":
                caught = any(
                    t["source_file"] == f and "BRACKET_GAP_CLOSED" in t["dq_reasons"] for t in lines
                )
            elif kind == "PRICE_ON_REQUEST":
                caught = any(
                    t["source_file"] == f
                    and t["sheet"] == sheet
                    and t["source_ref"] == cell
                    and t["on_request"]
                    for t in lines
                )
            flagged["tariff"].add(f)
        elif "/shipments/" in f:
            row = shipments.get((f, line - 1))
            if row is None:
                caught = False
            elif kind.startswith("ODD_PRICE_"):
                caught = "PRICE_DEVIATION" in priced.get(row["shipment_no"], {}).get(
                    "dq_reasons", []
                )
            else:
                caught = shipment_checks[kind](row)
            if row is not None:
                flagged["shipment"].add(row["shipment_no"])
        elif "/invoices/" in f:
            row = invoices.get((f, line - 1))
            caught = bool(row) and row["reason_guess"] == kind.removeprefix("INVOICE_")
            if row is not None:
                caught = (
                    caught
                    and ("INVOICE", f"{row['invoice_no']}#{row['shipment_no']}", kind) in in_review
                )
                flagged["invoice"].add((f, line - 1))
        stats[kind][1] += 1
        if caught:
            stats[kind][0] += 1
        else:
            missed.append(f"{kind}: {f} {loc} (original {p['original_value']!r})")
    return stats, missed, flagged


# --- false alarms ---------------------------------------------------------------------------


def false_alarms(conn, planted_keys: dict[str, set]) -> list[tuple[str, int, int, list[str]]]:
    """entity -> (rows checked, rows flagged without a planted issue, examples)."""
    out = []
    odd = {r["shipment_no"] for r in read_gt("shipments_clean.csv") if r["odd_price"]}
    shipments = rows(conn, "SELECT shipment_no, dq_status, dq_reasons FROM silver.shipment_priced")
    bad = [
        r
        for r in shipments
        if r["dq_status"] != "OK"
        and r["shipment_no"] not in planted_keys["shipment"]
        and r["shipment_no"] not in odd
    ]
    out.append(
        (
            "shipment",
            len(shipments),
            len(bad),
            [f"{r['shipment_no']} {r['dq_reasons']}" for r in bad[:5]],
        )
    )
    customers = rows(
        conn, "SELECT source_file, row_number, dq_status, dq_reasons FROM silver.customer_source"
    )
    bad = [
        r
        for r in customers
        if r["dq_status"] != "OK"
        and (r["source_file"], r["row_number"]) not in planted_keys["customer_source"]
    ]
    out.append(
        (
            "customer_source",
            len(customers),
            len(bad),
            [f"{r['source_file']}#{r['row_number']} {r['dq_reasons']}" for r in bad[:5]],
        )
    )
    contracts = rows(conn, "SELECT source_file, dq_status, dq_reasons FROM silver.contract")
    bad = [
        r
        for r in contracts
        if r["dq_status"] != "OK" and r["source_file"] not in planted_keys["contract"]
    ]
    out.append(
        (
            "contract",
            len(contracts),
            len(bad),
            [f"{r['source_file']} {r['dq_reasons']}" for r in bad[:5]],
        )
    )
    tl = rows(
        conn, "SELECT source_file, tariff_line_id, dq_status, dq_reasons FROM silver.tariff_line"
    )
    bad = [
        r for r in tl if r["dq_status"] != "OK" and r["source_file"] not in planted_keys["tariff"]
    ]
    out.append(
        (
            "tariff_line",
            len(tl),
            len(bad),
            [f"{r['tariff_line_id']} {r['dq_reasons']}" for r in bad[:5]],
        )
    )
    inv = rows(
        conn,
        "SELECT source_file, source_row, invoice_no, dq_status, dq_reasons "
        "FROM silver.invoice_check",
    )
    bad = [
        r
        for r in inv
        if r["dq_status"] != "OK"
        and (r["source_file"], r["source_row"]) not in planted_keys["invoice"]
    ]
    out.append(
        ("invoice", len(inv), len(bad), [f"{r['invoice_no']} {r['dq_reasons']}" for r in bad[:5]])
    )
    return out


# --- price history ------------------------------------------------------------------------------


def history_result(conn) -> tuple[TableResult, dict | None]:
    gt = {}
    for r in read_gt("lane_history_expected.csv"):
        key = (
            r["scope"],
            r["customer_no"] or None,
            r["from_plz2"],
            r["to_plz2"],
            r["service_type"],
            r["band_code"],
        )
        gt[key] = r
    db = {}
    for r in rows(conn, "SELECT * FROM ref.lane_price_history"):
        key = (
            r["scope"],
            r["customer_no"],
            r["from_plz2"],
            r["to_plz2"],
            r["service_type"],
            r["band_code"],
        )
        db[key] = r
    result = compare(
        "lane_price_history",
        gt,
        db,
        {
            "n": ("n", same_text),
            "p10": ("p10", same_amount),
            "median": ("median", same_amount),
            "p90": ("p90", same_amount),
            "measure": ("measure", same_text),
            "window_from": ("window_from", same_text),
            "window_to": ("window_to", same_text),
            "list_p10": ("list_p10", same_amount),
            "list_median": ("list_median", same_amount),
            "list_p90": ("list_p90", same_amount),
        },
    )
    example = db.get(("CUSTOMER", "4711", "20", "80", "GROUPAGE", "KG_2500"))
    return result, example


# --- report ---------------------------------------------------------------------------------


def status(ok: bool) -> str:
    return "met" if ok else "**missed**"


def main() -> int:
    sys.stdout.reconfigure(line_buffering=True, encoding="utf-8")
    if not GT_DIR.is_dir():
        print("No data/ground_truth: nothing to reconcile.")
        return 0
    try:
        conn = connect(autocommit=True)
    except DatabaseUnavailable as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    with conn:
        reference = reference_results(conn)
        shipments = shipment_result(conn)
        planted, missed, planted_keys = planted_results(conn)
        alarms = false_alarms(conn, planted_keys)
        history, example = history_result(conn)
        invoice_found = Counter(
            r["reason_guess"] for r in rows(conn, "SELECT reason_guess FROM silver.invoice_check")
        )
        queue = rows(
            conn,
            "SELECT entity, reason_code, count(*) AS n FROM ops.review_queue "
            "WHERE resolved_at IS NULL GROUP BY 1, 2 ORDER BY 1, 2",
        )
        resolved = conn.execute(
            "SELECT count(*) FROM ops.review_queue WHERE resolved_at IS NOT NULL"
        ).fetchone()[0]
        manual = conn.execute("SELECT count(*) FROM ref.customer_alias_manual").fetchone()[0]
        methods = conn.execute(
            "SELECT match_method, count(*) FROM silver.customer_match GROUP BY 1 ORDER BY 1"
        ).fetchall()

    ref_rows = sum(r.expected for r in reference)
    ref_ok = sum(r.rows_ok for r in reference)
    ref_rate = pct(ref_ok, ref_rows)
    alarm_rows = sum(a[1] for a in alarms)
    alarm_bad = sum(a[2] for a in alarms)
    alarm_rate = pct(alarm_bad, alarm_rows)
    planted_ok = all(pct(c, t) >= TARGET_PLANTED for c, t in planted.values())
    example_ok = (
        bool(example)
        and example["n"] == 14
        and (example["p10"], example["median"], example["p90"])
        == (Decimal("13.90"), Decimal("14.60"), Decimal("15.40"))
    )
    targets = {
        "Reference data 100 %": ref_rate >= TARGET_REFERENCE,
        "Shipments >= 99.5 % (exact, or wrong but flagged)": shipments.handled_rate
        >= TARGET_SHIPMENTS,
        "Planted issues >= 95 % per type": planted_ok,
        "False alarms <= 0.5 %": alarm_rate <= TARGET_FALSE_ALARMS,
        "Price history = lane_history_expected": history.rate >= TARGET_REFERENCE,
        "4711 example row n=14, 13.90 / 14.60 / 15.40": example_ok,
    }

    L: list[str] = []
    L += [
        "# Phase 6 reconciliation with the ground truth",
        "",
        "Written by `python scripts/reconcile_ground_truth.py` (last step of the pipeline). "
        "Compares `ref` and `silver` with `data/ground_truth` (synthetic data, phase 5). "
        "No timestamp: the file changes only when the results change; the time of every "
        "run is in `ops.run_summary`.",
        "",
        "## Targets",
        "",
        "| Target | Result | Status |",
        "|---|---|---|",
    ]
    values = [
        f"{ref_rate} % ({ref_ok} of {ref_rows} rows)",
        f"{shipments.handled_rate} % ({shipments.exact} exact, {shipments.flagged_wrong} flagged, "
        f"{len(shipments.silent_wrong)} silently wrong)",
        f"lowest {min(pct(c, t) for c, t in planted.values())} %",
        f"{alarm_rate} % ({alarm_bad} of {alarm_rows} rows)",
        f"{history.rate} % ({history.rows_ok} of {history.expected} lane rows)",
        f"n={example['n']}, {example['p10']} / {example['median']} / {example['p90']}"
        if example
        else "missing",
    ]
    for (name, ok), value in zip(targets.items(), values, strict=True):
        L.append(f"| {name} | {value} | {status(ok)} |")
    L += [
        "",
        "Customer names found in the files, by matching method: "
        + ", ".join(f"{m} {n}" for m, n in methods)
        + f". Manual decisions in `seeds/customer_alias_manual.csv`: {manual}.",
        "",
    ]

    L += [
        "## Reference data",
        "",
        "| Table | Expected | Found | Rows correct | Rate | Field differences |",
        "|---|---|---|---|---|---|",
    ]
    for r in reference:
        diffs = ", ".join(f"{k}: {v}" for k, v in r.field_errors.items()) or "none"
        L.append(f"| {r.name} | {r.expected} | {r.found} | {r.rows_ok} | {r.rate} % | {diffs} |")
    examples = [e for r in reference for e in r.examples]
    if examples:
        L += ["", "Examples of differences:", ""] + [f"- {e}" for e in examples[:15]]

    L += [
        "",
        "## Shipments",
        "",
        f"{shipments.total} shipments: {shipments.exact} exactly right in every compared field, "
        f"{shipments.flagged_wrong} with a wrong field but flagged (WARN/ERROR, review), "
        f"{len(shipments.silent_wrong)} wrong without a flag.",
        "",
        "Compared fields: " + ", ".join(SHIPMENT_FIELDS) + " (amounts within 0.01 EUR).",
        "",
        "| Field | Rows with a difference |",
        "|---|---|",
    ]
    for f, n in shipments.field_errors.most_common():
        L.append(f"| {f} | {n} |")
    if shipments.silent_wrong:
        L += ["", "Silently wrong (first 10):", ""] + [
            f"- {s}" for s in shipments.silent_wrong[:10]
        ]

    L += [
        "",
        "## Planted issues",
        "",
        "| Issue type | Planted | Caught | Rate | Status |",
        "|---|---|---|---|---|",
    ]
    for kind in sorted(planted):
        c, t = planted[kind]
        L.append(f"| {kind} | {t} | {c} | {pct(c, t)} % | {status(pct(c, t) >= TARGET_PLANTED)} |")
    L += ["", "Missed:" if missed else "Missed: none.", ""] + [f"- {m}" for m in missed[:30]]

    L += [
        "",
        "## False alarms",
        "",
        "Rows flagged WARN or ERROR although the source row has no planted issue.",
        "",
        "| Entity | Rows | False alarms | Rate | Examples |",
        "|---|---|---|---|---|",
    ]
    for name, total, bad, ex in alarms:
        L.append(f"| {name} | {total} | {bad} | {pct(bad, total)} % | {'; '.join(ex) or '-'} |")

    planted_invoices = Counter(
        p["issue_type"]
        for p in read_gt("planted_issues.csv")
        if p["issue_type"].startswith("INVOICE_")
    )
    L += ["", "## Invoices", "", "| Difference | Planted | Found (reason guess) |", "|---|---|---|"]
    for kind in ["FORGOTTEN_DISCOUNT", "DOUBLE_SURCHARGE", "MANUAL_REDUCTION", "UNEXPLAINED"]:
        L.append(
            f"| {kind} | {planted_invoices.get('INVOICE_' + kind, 0)} "
            f"| {invoice_found.get(kind, 0)} |"
        )
    L.append(
        f"| total | {sum(planted_invoices.values())} | "
        f"{sum(v for k, v in invoice_found.items() if k not in ('OK', 'SHIPMENT_UNKNOWN'))} |"
    )

    L += [
        "",
        "## Price history",
        "",
        "`ref.lane_price_history` vs `lane_history_expected.csv`: "
        f"{history.expected} expected lane rows, {history.found} found, "
        f"{history.rows_ok} identical (n, p10, median, p90, list p10/median/p90, measure, window).",
        "The generator was aligned to the pipeline's rule (decision 63): clean shipments only, no "
        "per-shipment prices, outliers beyond 3 x MAD removed, FTL per road km.",
        "",
    ]
    if history.field_errors:
        L += ["Differences: " + ", ".join(f"{k}: {v}" for k, v in history.field_errors.items()), ""]
        L += [f"- {e}" for e in history.examples]
    if example:
        L += [
            "",
            "**4711 example row:** "
            f"scope CUSTOMER, 20 -> 80, GROUPAGE, {example['band_code']}, n = {example['n']}, "
            f"p10 {example['p10']}, median {example['median']}, p90 {example['p90']}, "
            f"window {example['window_from']} to {example['window_to']} (exclusive).",
        ]

    L += ["", "## Review queue (open items)", "", "| Entity | Reason | Open |", "|---|---|---|"]
    for q in queue:
        L.append(f"| {q['entity']} | {q['reason_code']} | {q['n']} |")
    L.append(f"| | resolved so far | {resolved} |")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_bytes(("\n".join(L) + "\n").encode("utf-8"))
    print(f"Report: {REPORT.relative_to(PROJECT_ROOT).as_posix()}")
    for (name, ok), value in zip(targets.items(), values, strict=True):
        print(f"  {'OK    ' if ok else 'MISSED'} {name}: {value}")
    return 0 if all(targets.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
