"""Customer contracts: 40 German framework agreements (36 Word, 4 text-based PDF).

34 customers have a contract; 6 of them (including 4711) have a 2025 contract and a
renewed 2026 contract. The wording varies on purpose (validity, discount, diesel and toll
clauses). 2027 (phase 8): renewals with unchanged terms as new files, except a few
customers left without a 2027 contract on purpose. Planted: a typo in one customer
number, one validity given only as "für das Jahr 2026", one discount that is only stated
in a table.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from docx import Document
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, Spacer, Table

from data_generator.common import (
    D,
    Output,
    Planted,
    de_date,
    de_number,
    docx_bytes,
    fixed_datetime,
    pdf_bytes,
    py_rng,
)
from data_generator.model import Contract, Customer

Y2025, Y2026, Y2027 = date(2025, 1, 1), date(2026, 1, 1), date(2027, 1, 1)
MONTHS_DE = [
    "Januar",
    "Februar",
    "März",
    "April",
    "Mai",
    "Juni",
    "Juli",
    "August",
    "September",
    "Oktober",
    "November",
    "Dezember",
]


def _decimal_steps(spec: dict[str, str]) -> list[Decimal]:
    low, high, step = D(spec["min"]), D(spec["max"]), D(spec["step"])
    values, v = [], low
    while v <= high:
        values.append(v)
        v += step
    return values


def build_contracts(cfg: dict[str, Any], customers: list[Customer]) -> list[Contract]:
    cc = cfg["contracts"]
    ex = cfg["example"]
    rng = py_rng(cfg["seed"], "contracts")
    by_no = {c.customer_no: c for c in customers}

    # who has a contract: never the inactive customers
    candidates = [
        c.customer_no
        for c in customers
        if c.status != "INACTIVE" and c.customer_no != ex["customer_no"]
    ]
    with_contract = sorted([ex["customer_no"], *rng.sample(candidates, cc["with_contract"] - 1)])
    others = [n for n in with_contract if n != ex["customer_no"]]

    # own price lists: active customers outside the retail partner group
    own_pool = [
        n for n in others if by_no[n].status == "ACTIVE" and by_no[n].group != "RETAIL_PARTNERS"
    ]
    own_tariff = sorted(rng.sample(own_pool, cfg["tariffs"]["customer_tariffs"]))
    two_versions = own_tariff[-1]  # this customer's price list exists for 2025 and 2026
    renew_pool = [n for n in others if n not in own_tariff]
    renewed = sorted([ex["customer_no"], *rng.sample(renew_pool, cc["renewed"] - 1)])

    # contract periods
    periods: list[tuple[str, date, date]] = []
    for no in with_contract:
        if no in renewed:
            periods += [(no, Y2025, Y2026), (no, Y2026, Y2027)]
        elif no == two_versions:
            periods.append((no, Y2025, Y2027))
        elif no in own_tariff:
            periods.append((no, Y2026, Y2027))
        else:
            two_year = rng.random() < cc["two_year_share"]
            periods.append((no, Y2025 if two_year else Y2026, Y2027))

    discounts = _decimal_steps(cc["discount_pct"])
    toll_modes = cc["toll_modes"]
    per_km = [
        v / 1000
        for v in range(
            int(D(cc["toll_per_km_eur"]["min"]) * 1000),
            int(D(cc["toll_per_km_eur"]["max"]) * 1000) + 1,
        )
    ]
    contracts = []
    for no, start, end in periods:
        cu = by_no[no]
        if no == ex["customer_no"]:
            disc = D(cc["example_2025_discount"] if start == Y2025 else cc["example_2026_discount"])
            diesel_mode, diesel_pct = "FLOATER", None
            toll_mode, toll_value = "PERCENT", D(cfg["surcharges_2026"]["TOLL"]["value"])
        else:
            disc = Decimal(0) if no in own_tariff else rng.choice(discounts)
            fixed = rng.random() < cc["diesel_fixed_share"]
            diesel_mode = "FIXED" if fixed else "FLOATER"
            diesel_pct = D(rng.choice(cc["diesel_fixed_pct"])) if fixed else None
            toll_mode = rng.choices(
                sorted(toll_modes), [toll_modes[k] for k in sorted(toll_modes)]
            )[0]
            toll_value = (
                D(rng.choice(cc["toll_percent_values"]))
                if toll_mode == "PERCENT"
                else D(str(rng.choice(per_km)))
                if toll_mode == "PER_KM"
                else None
            )
        if no in own_tariff:
            basis, ref = "CUSTOMER", f"KT-{no}"
        elif cu.group == "RETAIL_PARTNERS":
            basis, ref = "GROUP", "GRP-RETAIL_PARTNERS"
        else:
            basis, ref = "STANDARD", "STD"
        contracts.append(
            Contract(
                contract_id=f"RV-{start.year}-{no}",
                customer_no=no,
                valid_from=start,
                valid_to=end,
                price_basis=basis,
                tariff_ref=ref,
                discount_pct=disc,
                diesel_mode=diesel_mode,
                diesel_fixed_pct=diesel_pct,
                toll_mode=toll_mode,
                toll_value=toll_value,
                payment_terms_days=cu.payment_terms_days,
                file="",
                file_format="docx",
            )
        )

    # file formats and planted variants (never the example customer)
    plain = [i for i, c in enumerate(contracts) if c.customer_no != ex["customer_no"]]
    pdfs = set(rng.sample(plain, cc["pdf_count"]))
    docx_plain = [i for i in plain if i not in pdfs]
    year_only = rng.choice(
        [
            i
            for i in docx_plain
            if (contracts[i].valid_from, contracts[i].valid_to) == (Y2026, Y2027)
        ]
    )
    rest = [i for i in docx_plain if i != year_only]
    typo, table = rng.sample(rest, 2)
    while contracts[table].discount_pct == 0:
        table = rng.choice([i for i in rest if i != typo])
    variants = {year_only: "YEAR_ONLY", typo: "CUSTOMER_NO_TYPO", table: "DISCOUNT_TABLE"}
    final = []
    for i, c in enumerate(contracts):
        fmt = "pdf" if i in pdfs else "docx"
        final.append(
            Contract(
                **{
                    **c.__dict__,
                    "file": f"contracts/contract_{c.customer_no}_{c.valid_from.year}.{fmt}",
                    "file_format": fmt,
                    "variant": variants.get(i, "NORMAL"),
                }
            )
        )
    return final + renewals_2027(cfg, final)


def renewals_2027(cfg: dict[str, Any], contracts: list[Contract]) -> list[Contract]:
    """Yearly price update (phase 8): contracts ending 31.12.2026 renewed for 2027 with the
    same terms, as new Word files; a few customers deliberately get no renewal (never 4711).
    Own random stream, appended after all other contracts, so earlier files stay unchanged."""
    if "year_2027" not in cfg:
        return []
    rng = py_rng(cfg["seed"], "contracts-2027")
    ending = sorted((c for c in contracts if c.valid_to == Y2027), key=lambda c: c.customer_no)
    pool = [c.customer_no for c in ending if c.customer_no != cfg["example"]["customer_no"]]
    skipped = set(rng.sample(pool, cfg["year_2027"]["contracts_not_renewed"]))
    y2028 = date(2028, 1, 1)
    return [
        Contract(
            **{
                **c.__dict__,
                "contract_id": f"RV-2027-{c.customer_no}",
                "valid_from": Y2027,
                "valid_to": y2028,
                "file": f"contracts/contract_{c.customer_no}_2027.docx",
                "file_format": "docx",
                "variant": "NORMAL",
            }
        )
        for c in ending
        if c.customer_no not in skipped
    ]


# --- text --------------------------------------------------------------------------------------


def pct(value: Decimal) -> str:
    text = de_number(value, 1, thousands=False)
    return text[:-2] if text.endswith(",0") else text


def _validity(rng, c: Contract) -> str:
    end = date(c.valid_to.year - 1, 12, 31)
    if c.variant == "YEAR_ONLY":
        return f"Dieser Vertrag gilt für das Jahr {c.valid_from.year}."
    options = [
        f"Der Vertrag gilt vom {de_date(c.valid_from)} bis {de_date(end)}.",
        f"Laufzeit: {de_date(c.valid_from)} – {de_date(end)}.",
        f"Der Vertrag tritt am {c.valid_from.day}. {MONTHS_DE[c.valid_from.month - 1]} "
        f"{c.valid_from.year} in Kraft und endet am {end.day}. {MONTHS_DE[end.month - 1]} "
        f"{end.year}.",
    ]
    return rng.choice(options)


CURRENT_VERSION = "in der jeweils gültigen Fassung"


def _price_basis(c: Contract) -> str:
    if c.price_basis == "CUSTOMER":
        return (
            f"Grundlage der Frachtberechnung ist der Kundentarif {c.tariff_ref} {CURRENT_VERSION}."
        )
    if c.price_basis == "GROUP":
        return (
            "Grundlage der Frachtberechnung ist der Verbandstarif Handelspartner "
            "(GRP-RETAIL_PARTNERS)."
        )
    if c.valid_to.year - c.valid_from.year > 1:
        return f"Grundlage der Frachtberechnung ist der Haustarif {CURRENT_VERSION}."
    return (
        f"Grundlage der Frachtberechnung ist der Haustarif {c.valid_from.year} des Auftragnehmers."
    )


def _discount(rng, c: Contract) -> str:
    if c.discount_pct == 0:
        return "Auf die Tarifpreise wird kein Rabatt gewährt."
    p = pct(c.discount_pct)
    return rng.choice(
        [
            f"Der Auftragnehmer gewährt einen Rabatt von {p} % auf die Grundfracht.",
            f"Der Auftraggeber erhält einen Nachlass von {p} Prozent auf die Grundfracht.",
            f"Auf die Grundfracht werden {p} v.H. Rabatt gewährt.",
            f"Rabatt {p} % auf die Grundfracht.",
        ]
    )


def _diesel(c: Contract) -> str:
    if c.diesel_mode == "FIXED":
        return (
            f"Es gilt ein pauschaler Dieselzuschlag von {pct(c.diesel_fixed_pct)} % auf die "
            "Nettofracht, unabhängig von der Entwicklung des Dieselpreises."
        )
    return (
        "Der Dieselzuschlag richtet sich nach dem Dieselfloater des Auftragnehmers. "
        "Maßgeblich ist der Dieselpreis des Vormonats."
    )


def _toll(c: Contract) -> str:
    if c.toll_mode == "INCLUDED":
        return "Die Maut ist in den vereinbarten Frachtpreisen enthalten."
    if c.toll_mode == "PER_KM":
        return f"Die Maut wird mit {de_number(c.toll_value, 3)} EUR je Lastkilometer berechnet."
    return f"Die Maut wird mit {pct(c.toll_value)} % der Nettofracht berechnet."


def contract_paragraphs(rng, c: Contract, cu: Customer, company: dict) -> list[tuple[str, str]]:
    """(style, text) pairs; style is TITLE, HEAD, TEXT or TABLE (the discount table)."""
    addr = company["address"]
    shown_no = c.customer_no
    if c.variant == "CUSTOMER_NO_TYPO":
        shown_no = c.customer_no[0] + c.customer_no[2] + c.customer_no[1] + c.customer_no[3]
        if shown_no == c.customer_no:
            shown_no = c.customer_no[:3] + str((int(c.customer_no[3]) + 1) % 10)
    signed = date(c.valid_from.year - 1, 12, rng.randint(1, 20))
    paras = [
        ("TITLE", "Rahmenvertrag über nationale Stückgut- und Ladungsverkehre"),
        ("TEXT", f"Vertragsnummer: {c.contract_id}"),
        ("TEXT", "zwischen"),
        (
            "TEXT",
            f"{company['name']}, {addr['street']}, {addr['postal_code']} {addr['city']}"
            " – nachfolgend Auftragnehmer –",
        ),
        ("TEXT", "und"),
        (
            "TEXT",
            f"{cu.name}, {cu.street}, {cu.plz} {cu.city}, Kundennummer {shown_no}"
            " – nachfolgend Auftraggeber –",
        ),
        ("HEAD", "§ 1 Gegenstand"),
        (
            "TEXT",
            "Der Auftragnehmer übernimmt für den Auftraggeber Transporte von Stückgut, "
            "Teilladungen und Komplettladungen innerhalb Deutschlands.",
        ),
        ("HEAD", "§ 2 Laufzeit"),
        ("TEXT", _validity(rng, c)),
        ("HEAD", "§ 3 Preise und Rabatt"),
        ("TEXT", _price_basis(c)),
    ]
    if c.variant == "DISCOUNT_TABLE":
        paras.append(("TEXT", "Es gelten die folgenden Konditionen:"))
        paras.append(("TABLE", f"Leistung|Rabatt\nStückgut national|{pct(c.discount_pct)} %"))
    else:
        paras.append(("TEXT", _discount(rng, c)))
    paras += [
        ("HEAD", "§ 4 Dieselzuschlag"),
        ("TEXT", _diesel(c)),
        ("HEAD", "§ 5 Maut"),
        ("TEXT", _toll(c)),
        ("HEAD", "§ 6 Nebenleistungen"),
        (
            "TEXT",
            "Nebenleistungen und Zuschläge werden nach der Zuschlagsliste des "
            "Auftragnehmers in der jeweils gültigen Fassung berechnet.",
        ),
        ("HEAD", "§ 7 Zahlungsbedingungen"),
        ("TEXT", f"Rechnungen sind innerhalb von {c.payment_terms_days} Tagen ohne Abzug zahlbar."),
        ("TEXT", f"{addr['city']}, den {de_date(signed)}"),
        ("TEXT", "______________________________          ______________________________"),
        ("TEXT", f"{company['name']}                            {cu.name}"),
    ]
    return paras


def render_contracts(
    cfg: dict[str, Any], contracts: list[Contract], customers: list[Customer], company: dict
) -> Output:
    out = Output()
    rng = py_rng(cfg["seed"], "contracts-text")
    by_no = {c.customer_no: c for c in customers}
    stamp = fixed_datetime(cfg)
    author = company["name"]
    styles = getSampleStyleSheet()
    for c in contracts:
        paras = contract_paragraphs(rng, c, by_no[c.customer_no], company)
        title = f"Rahmenvertrag {c.contract_id}"
        if c.file_format == "docx":
            doc = Document()
            for style, text in paras:
                if style == "TITLE":
                    doc.add_heading(text, level=1)
                elif style == "HEAD":
                    doc.add_heading(text, level=2)
                elif style == "TABLE":
                    rows = [r.split("|") for r in text.split("\n")]
                    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
                    for r, cells in enumerate(rows):
                        for k, value in enumerate(cells):
                            table.cell(r, k).text = value
                else:
                    doc.add_paragraph(text)
            data = docx_bytes(doc, stamp, author, title)
        else:
            flow = []
            for style, text in paras:
                if style == "TABLE":
                    flow.append(Table([r.split("|") for r in text.split("\n")]))
                else:
                    st = {"TITLE": "Title", "HEAD": "Heading3"}.get(style, "Normal")
                    flow.append(Paragraph(text, styles[st]))
                    flow.append(Spacer(1, 4))
            data = pdf_bytes(flow, author, title)
        out.add(c.file, data)
        if c.variant == "CUSTOMER_NO_TYPO":
            shown = [t for s, t in paras if "Kundennummer" in t][0].split("Kundennummer ")[1][:4]
            out.planted.append(
                Planted(
                    c.file,
                    "parties, customer number",
                    "CUSTOMER_NO_TYPO",
                    shown,
                    c.customer_no,
                    "match the customer by name and address; review",
                )
            )
        elif c.variant == "YEAR_ONLY":
            out.planted.append(
                Planted(
                    c.file,
                    "§ 2 Laufzeit",
                    "VALIDITY_YEAR_ONLY",
                    f"für das Jahr {c.valid_from.year}",
                    f"{c.valid_from} to {c.valid_to}",
                    "valid_from = 1 January, valid_to = 1 January of the next year",
                )
            )
        elif c.variant == "DISCOUNT_TABLE":
            out.planted.append(
                Planted(
                    c.file,
                    "§ 3 table",
                    "DISCOUNT_IN_TABLE",
                    f"{pct(c.discount_pct)} %",
                    str(c.discount_pct),
                    "read the discount from the table",
                )
            )
    return out
