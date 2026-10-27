"""Customers: master data in the new ERP export (CSV) and the old system (fixed width).

The ERP export holds 36 customers, the old system 30 (4 of them only there, with older
spellings and a different column order). Planted: two postcodes that lost their leading
zero, one "D-" prefix, one duplicate row and one name with a trailing space.
"""

from __future__ import annotations

import random
import unicodedata
from typing import Any

from faker import Faker

from data_generator.common import (
    D,
    NameGuard,
    Output,
    Planted,
    csv_bytes,
    de_number,
    derived_seed,
    fixed_width_bytes,
    py_rng,
)
from data_generator.model import Customer
from data_generator.reference import Reference
from data_generator.wordlists import NAME_PARTS, STREET_STEMS, STREET_SUFFIXES, TRADES

ERP_FILE = "customers/customers_erp.csv"
LEGACY_FILE = "customers/customers_legacy.txt"

STATUS_DE = {"ACTIVE": "aktiv", "INACTIVE": "inaktiv", "BLOCKED": "gesperrt"}
LEGACY_GROUP = {
    "INDUSTRY": "IND",
    "RETAIL": "HAN",
    "AUTOMOTIVE": "KFZ",
    "FOOD": "LEB",
    "RETAIL_PARTNERS": "HPN",
}
LEGACY_STATUS = {"ACTIVE": "A", "INACTIVE": "I", "BLOCKED": "S"}

TRANSLIT = {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}


def transliterate(text: str) -> str:
    return "".join(TRANSLIT.get(ch, ch) for ch in text)


def ascii_slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", transliterate(text)).encode("ascii", "ignore").decode()
    return "".join(ch for ch in plain.lower() if ch.isalnum() or ch == "-").strip("-")


def counts_by_share(shares: dict[str, float], total: int) -> dict[str, int]:
    """Whole counts per key that add up to total (largest remainder, keys sorted)."""
    keys = sorted(shares)
    raw = {k: shares[k] * total for k in keys}
    counts = {k: int(raw[k]) for k in keys}
    rest = total - sum(counts.values())
    for k in sorted(keys, key=lambda k: (-(raw[k] - counts[k]), k))[:rest]:
        counts[k] += 1
    return counts


def _typo(rng: random.Random, word: str) -> str:
    """Swap two neighbouring letters inside the word (never the first letter)."""
    positions = [
        i
        for i in range(1, len(word) - 1)
        if word[i].isalpha() and word[i + 1].isalpha() and word[i] != word[i + 1]
    ]
    i = rng.choice(positions)
    return word[:i] + word[i + 1] + word[i] + word[i + 2 :]


def make_aliases(rng: random.Random, short: str, form: str, legacy: str, k: int) -> list[str]:
    name = f"{short} {form}"
    candidates = []
    if "GmbH" in form:
        candidates.append(f"{short} {form.replace('GmbH', 'G.m.b.H.')}")
    if form == "GmbH & Co. KG":
        candidates.append(f"{short} GmbH & Co KG")
    if transliterate(name) != name:
        candidates.append(transliterate(name))
    candidates.append(short)
    candidates.append(f"{_typo(rng, short)} {form}")
    candidates.append(name.upper())
    candidates = [c for c in dict.fromkeys(candidates) if c not in (name, legacy)]
    return [legacy, *rng.sample(candidates, min(k - 1, len(candidates)))]


def build_customers(cfg: dict[str, Any], ref: Reference, guard: NameGuard) -> list[Customer]:
    c = cfg["customers"]
    ex = cfg["example"]
    seed = cfg["seed"]
    rng = py_rng(seed, "customers")
    faker = Faker("de_DE")
    faker.seed_instance(derived_seed(seed, "persons"))

    count = c["count"]
    numbers = sorted(
        {ex["customer_no"]}
        | {
            str(n)
            for n in rng.sample(
                [n for n in range(1000, 9900) if str(n) != ex["customer_no"]], count - 1
            )
        }
    )
    others = [n for n in numbers if n != ex["customer_no"]]

    # groups: exact counts, the example customer takes one INDUSTRY place
    group_counts = counts_by_share(c["groups"], count)
    group_counts[ex["group"]] -= 1
    labels = [g for g in sorted(group_counts) for _ in range(group_counts[g])]
    rng.shuffle(labels)
    groups = dict(zip(others, labels, strict=True))
    groups[ex["customer_no"]] = ex["group"]

    # location: catchment (incl. the example), 0xxxx postcodes, the rest of Germany
    areas = ref.plz_by_area()
    catchment_areas = [a for a in sorted(areas) if a in ref.catchment]
    zero_areas = [a for a in sorted(areas) if a.startswith("0")]
    other_areas = [a for a in sorted(areas) if a not in ref.catchment and not a.startswith("0")]
    n_catch = round(c["in_catchment_share"] * count) - 1
    order = others[:]
    rng.shuffle(order)
    zero_customers = sorted(order[: c["leading_zero_customers"]])
    catch_customers = set(
        order[c["leading_zero_customers"] : c["leading_zero_customers"] + n_catch]
    )

    # status and file membership (the inactive customers only exist in the old system)
    status_pool = [n for n in order if n not in zero_customers]
    inactive = status_pool[-c["inactive"] :]
    blocked = status_pool[-c["inactive"] - c["blocked"] : -c["inactive"]]
    legacy_only = set(inactive) | set(status_pool[: c["legacy_only"] - len(inactive)])
    erp_members = [n for n in numbers if n not in legacy_only]
    rest = [n for n in erp_members if n != ex["customer_no"]]
    in_both = {ex["customer_no"]} | set(rng.sample(rest, c["legacy_count"] - c["legacy_only"] - 1))

    used_parts = {ex["name"].split()[0]}
    phones = rng.sample(range(1000, 10000), count)
    customers = []
    for i, no in enumerate(numbers):
        group = groups[no]
        if no == ex["customer_no"]:
            short, form, plz = ex["name"], ex["legal_form"], ex["plz"]
        else:
            form = rng.choices(
                sorted(c["legal_forms"]),
                weights=[c["legal_forms"][k] for k in sorted(c["legal_forms"])],
            )[0]
            while True:
                part = rng.choice(NAME_PARTS)
                short = f"{part} {rng.choice(TRADES[group])}"
                if part not in used_parts and guard.check(f"{short} {form}"):
                    used_parts.add(part)
                    break
            if no in zero_customers:
                area = rng.choice(zero_areas)
            elif no in catch_customers:
                area = rng.choice(catchment_areas)
            else:
                area = rng.choice(other_areas)
            plz = rng.choice(areas[area])
        while True:
            street = (
                f"{rng.choice(STREET_STEMS)}{rng.choice(STREET_SUFFIXES)} {rng.randint(1, 160)}"
            )
            if guard.check(street):
                break
        while True:
            first, last = faker.first_name(), faker.last_name()
            if guard.check(f"{first} {last}"):
                break
        k = rng.randint(c["aliases"]["min"], c["aliases"]["max"])
        legacy_name = transliterate(f"{short} {form}").upper()
        limit = c["credit_limit_eur"]
        domain = ascii_slug(short.replace(" ", "-"))
        status = "INACTIVE" if no in inactive else "BLOCKED" if no in blocked else "ACTIVE"
        customers.append(
            Customer(
                customer_no=no,
                short_name=short,
                legal_form=form,
                street=street,
                plz=plz,
                city=ref.postcodes[plz].city,
                contact_first=first,
                contact_last=last,
                email=f"{ascii_slug(first)}.{ascii_slug(last)}@{domain}.example",
                phone=f"+49 30 0000{phones[i]:04d}",
                payment_terms_days=rng.choice(c["payment_terms_days"]),
                group=group,
                credit_limit=D(rng.randrange(limit["min"], limit["max"] + 1, limit["step"])),
                status=status,
                aliases=tuple(make_aliases(rng, short, form, legacy_name, k)),
                legacy_name=legacy_name,
                in_erp=no not in legacy_only,
                in_legacy=no in legacy_only or no in in_both,
            )
        )
    return customers


def render_customers(cfg: dict[str, Any], customers: list[Customer]) -> Output:
    out = Output()
    rng = py_rng(cfg["seed"], "customers-files")

    # --- new ERP export --------------------------------------------------------------------
    header = [
        "Kundennummer",
        "Firma",
        "Strasse",
        "PLZ",
        "Ort",
        "Ansprechpartner",
        "E-Mail",
        "Telefon",
        "Zahlungsziel",
        "Kundengruppe",
        "Kreditlimit",
        "Status",
    ]
    erp = [cu for cu in customers if cu.in_erp]
    candidates = [
        cu
        for cu in erp
        if cu.customer_no != cfg["example"]["customer_no"] and not cu.plz.startswith("0")
    ]
    trailing = rng.choice(candidates)
    duplicate = rng.choice([cu for cu in candidates if cu is not trailing])
    rows: list[list[str]] = []
    for cu in erp:
        name, plz = cu.name, cu.plz
        line = len(rows) + 2  # line 1 is the header
        if plz.startswith("0"):
            plz = plz[1:]
            out.planted.append(
                Planted(
                    ERP_FILE,
                    f"line {line}, column PLZ",
                    "LOST_LEADING_ZERO",
                    plz,
                    cu.plz,
                    "pad to 5 digits with a leading zero",
                )
            )
        if cu is trailing:
            name = name + " "
            out.planted.append(
                Planted(
                    ERP_FILE,
                    f"line {line}, column Firma",
                    "TRAILING_SPACE",
                    name,
                    cu.name,
                    "trim spaces",
                )
            )
        row = [
            cu.customer_no,
            name,
            cu.street,
            plz,
            cu.city,
            cu.contact,
            cu.email,
            cu.phone,
            f"{cu.payment_terms_days} Tage netto",
            cu.group,
            de_number(cu.credit_limit),
            STATUS_DE[cu.status],
        ]
        rows.append(row)
        if cu is duplicate:
            rows.append(list(row))
            out.planted.append(
                Planted(
                    ERP_FILE,
                    f"line {line + 1}",
                    "DUPLICATE_ROW",
                    f"customer {cu.customer_no} repeated",
                    f"line {line}",
                    "keep one row per customer number",
                )
            )
    out.add(ERP_FILE, csv_bytes(header, rows))

    # --- old system export (fixed width, cp1252, older spellings) ---------------------------
    columns = [
        ("KUNDNR", 7, "L"),
        ("PLZ", 9, "L"),
        ("ORT", 26, "L"),
        ("NAME1", 42, "L"),
        ("STRASSE", 30, "L"),
        ("TELEFON", 18, "L"),
        ("ZZIEL", 6, "R"),
        ("KDGRP", 6, "L"),
        ("KREDIT", 10, "R"),
        ("ST", 2, "L"),
    ]
    legacy = [cu for cu in customers if cu.in_legacy]
    prefixed = rng.choice([cu for cu in legacy if not cu.plz.startswith("0")])
    rows = []
    for cu in legacy:
        plz = cu.plz
        if cu is prefixed:
            plz = f"D-{cu.plz}"
            out.planted.append(
                Planted(
                    LEGACY_FILE,
                    f"line {len(rows) + 2}, column PLZ",
                    "COUNTRY_PREFIX",
                    plz,
                    cu.plz,
                    "remove the D- prefix",
                )
            )
        rows.append(
            [
                cu.customer_no,
                plz,
                cu.city,
                cu.legacy_name,
                cu.street.upper(),
                cu.phone,
                cu.payment_terms_days,
                LEGACY_GROUP[cu.group],
                int(cu.credit_limit),
                LEGACY_STATUS[cu.status],
            ]
        )
    out.add(LEGACY_FILE, fixed_width_bytes(columns, rows))
    return out
