"""What a quote document shows, in one structure for the PDF and the Excel file.

Everything comes from the stored quote: the line amounts, net, VAT and gross exactly as
the engine stored them (Decimal); the line texts in the document's language
(services/line_text.py). The company block (address, register, VAT id, bank) comes from
ref.company_profile, which is loaded from config/company.yaml. Customer documents never
contain cost, margin, history or decision reasons (decision 87).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

import psycopg
from psycopg.rows import dict_row

from quote_api.services import line_text, reference, views

LABELS = {
    "de": {
        "title": "Angebot",
        "quote_no": "Angebotsnummer",
        "version": "Version",
        "issue_date": "Datum",
        "valid_until": "Gültig bis",
        "reference": "Ihre Referenz",
        "customer": "Kunde",
        "customer_no": "Kundennummer",
        "shipment": "Sendung",
        "service": "Serviceart",
        "pickup": "Abholung",
        "delivery": "Zustellung",
        "pickup_date": "Abholdatum",
        "goods": "Ware",
        "chargeable": "Frachtpflichtiges Gewicht",
        "charges": "Preisbestandteile",
        "description": "Beschreibung",
        "basis": "Basis",
        "rate": "Satz",
        "quantity": "Menge",
        "unit": "Einheit",
        "currency": "Währung",
        "amount": "Betrag",
        "net": "Summe netto",
        "vat": "MwSt. {rate} %",
        "gross": "Gesamt brutto",
        "notes": "Hinweise",
        "terms": "Bedingungen",
        "register": "Register",
        "vat_id": "USt-IdNr.",
        "managing_director": "Geschäftsführung",
        "bank": "Bank",
        "page": "Seite",
        "of": "von",
        "packages": "{qty} x {packaging}",
        "status": "Status",
        "client": "Auftraggeber",
        "shipment_details": "Sendungsdaten",
        "subtotal": "Zwischensumme netto",
        "vat_rate": "MwSt.-Satz",
        "total": "Gesamt brutto",
    },
    "en": {
        "title": "Quote",
        "quote_no": "Quote number",
        "version": "Version",
        "issue_date": "Date",
        "valid_until": "Valid until",
        "reference": "Your reference",
        "customer": "Customer",
        "customer_no": "Customer number",
        "shipment": "Shipment",
        "service": "Service",
        "pickup": "Pickup",
        "delivery": "Delivery",
        "pickup_date": "Pickup date",
        "goods": "Goods",
        "chargeable": "Chargeable weight",
        "charges": "Charges",
        "description": "Description",
        "basis": "Basis",
        "rate": "Rate",
        "quantity": "Quantity",
        "unit": "Unit",
        "currency": "Currency",
        "amount": "Amount",
        "net": "Total net",
        "vat": "VAT {rate} %",
        "gross": "Total gross",
        "notes": "Notes",
        "terms": "Terms",
        "register": "Register",
        "vat_id": "VAT id",
        "managing_director": "Managing director",
        "bank": "Bank",
        "page": "Page",
        "of": "of",
        "packages": "{qty} x {packaging}",
        "status": "Status",
        "client": "Client",
        "shipment_details": "Shipment details",
        "subtotal": "Subtotal net",
        "vat_rate": "VAT rate",
        "total": "Total gross",
    },
}

BASIS = {
    "de": {
        "FLAT": "pauschal",
        "PER_100KG": "je 100 kg",
        "PER_KM": "je km",
        "PER_LDM": "je Lademeter",
        "PER_PALLET": "je Palette",
        "PERCENT": "Prozent",
    },
    "en": {
        "FLAT": "flat",
        "PER_100KG": "per 100 kg",
        "PER_KM": "per km",
        "PER_LDM": "per loading metre",
        "PER_PALLET": "per pallet",
        "PERCENT": "percent",
    },
}


@dataclass
class DocLine:
    description: str
    basis: str  # FLAT, PER_100KG, PERCENT, ...
    basis_text: str
    rate: Decimal  # negative for reductions (discount), so Rate x Quantity keeps the sign
    quantity: Decimal
    unit: str
    amount: Decimal


@dataclass
class DocumentData:
    language: str
    labels: dict
    quote_no: str
    version: int
    status: str
    service_level: str
    issue_date: date
    valid_until: date
    customer_reference: str | None
    customer_no: str | None
    customer_lines: list[str]
    pickup: str
    pickup_date: date
    delivery: str
    goods: list[str]
    chargeable_text: str | None
    lines: list[DocLine]
    net: Decimal
    vat_rate: Decimal
    vat: Decimal
    gross: Decimal
    notes: list[str]
    terms: list[str]
    company: dict
    footer: list[str] = field(default_factory=list)


def _date(value: date, lang: str) -> str:
    return value.strftime("%d.%m.%Y") if lang == "de" else value.isoformat()


def money_text(value: Decimal, lang: str) -> str:
    text = f"{value:,.2f}"
    if lang == "de":
        text = text.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{text} EUR"


def _service_name(conn: psycopg.Connection, code: str, lang: str) -> str:
    row = conn.execute(
        "SELECT name_de, name_en FROM ref.service_level WHERE code = %s", (code,)
    ).fetchone()
    return (row[0] if lang == "de" else row[1]) if row else code


def _company(conn: psycopg.Connection, today: date) -> dict:
    with conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute(
            "SELECT name, street, plz, city, country, phone, email, website, vat_id, "
            "register_court, register_no, managing_director, iban, bic, bank_name "
            "FROM ref.company_profile WHERE valid_from <= %s ORDER BY valid_from DESC LIMIT 1",
            (today,),
        ).fetchone()
    return {k: (str(v).strip() if v is not None else None) for k, v in (row or {}).items()}


def _customer(conn: psycopg.Connection, row: dict) -> tuple[str | None, list[str]]:
    rfq = conn.execute(
        "SELECT guest_company, guest_email FROM quote.rfq WHERE rfq_id = %s", (row["rfq_id"],)
    ).fetchone()
    if row["customer_id"]:
        c = conn.execute(
            "SELECT name, street, plz, city FROM ref.customer "
            "WHERE customer_no = %s AND is_current",
            (row["customer_id"],),
        ).fetchone()
        if c:
            return row["customer_id"], [x for x in (c[0], c[1], f"{c[2] or ''} {c[3] or ''}") if x]
        return row["customer_id"], []
    company, email = rfq if rfq else (None, None)
    return None, [x for x in (company, email) if x]


def build(conn: psycopg.Connection, row: dict, lang: str, today: date) -> DocumentData:
    """row = views.latest(...) of a quote whose price has been shown."""
    labels = LABELS[lang]
    stored = conn.execute(
        "SELECT charge_code, description, basis, rate, quantity, unit, amount_eur, vat_rate "
        "FROM quote.quote_line WHERE quote_id = %s AND version = %s ORDER BY line_no",
        (row["quote_id"], row["version"]),
    ).fetchall()
    texts = line_text.localize_lines(
        conn, [{"charge_code": s[0], "description": s[1]} for s in stored], lang
    )
    lines = []
    for s, t in zip(stored, texts, strict=True):
        rate, amount = Decimal(s[3]), Decimal(s[6])
        if amount < 0 < rate:
            rate = -rate  # a reduction: Rate x Quantity gives the negative amount
        lines.append(
            DocLine(
                description=t["description"],
                basis=s[2],
                basis_text=BASIS[lang].get(s[2], s[2]),
                rate=rate,
                quantity=Decimal(s[4]),
                unit=s[5],
                amount=amount,
            )
        )
    vat_rate = Decimal(stored[0][7]) if stored else Decimal(0)
    customer_no, customer_lines = _customer(conn, row)
    goods = [
        f"{g.quantity} x {g.packaging}"
        + (f" ({g.description})" if g.description else "")
        + (f", {g.total_weight_kg} kg" if g.total_weight_kg is not None else "")
        for g in views.goods(conn, row["rfq_id"])
    ]
    weight = views.chargeable_weight(row)
    detail = views.detail(conn, row, today, lang)
    company = _company(conn, today)
    register = " ".join(x for x in (company.get("register_court"), company.get("register_no")) if x)
    bank = ", ".join(
        x
        for x in (
            company.get("bank_name"),
            f"IBAN {company['iban']}" if company.get("iban") else None,
            f"BIC {company['bic']}" if company.get("bic") else None,
        )
        if x
    )
    footer = [
        " · ".join(
            x
            for x in (
                company.get("name"),
                company.get("street"),
                f"{company.get('plz') or ''} {company.get('city') or ''}".strip(),
            )
            if x
        ),
        " · ".join(
            x
            for x in (
                f"{labels['register']}: {register}" if register else None,
                f"{labels['vat_id']}: {company['vat_id']}" if company.get("vat_id") else None,
                f"{labels['managing_director']}: {company['managing_director']}"
                if company.get("managing_director")
                else None,
            )
            if x
        ),
        f"{labels['bank']}: {bank}" if bank else "",
    ]
    return DocumentData(
        language=lang,
        labels=labels,
        quote_no=row["quote_id"],
        version=row["version"],
        status=row["status"],
        service_level=_service_name(conn, row["service_level"], lang),
        issue_date=row["issue_date"],
        valid_until=row["valid_until"],
        customer_reference=row["customer_reference"],
        customer_no=customer_no,
        customer_lines=customer_lines,
        pickup=f"{row['pickup_plz']} {row['pickup_city'] or ''}".strip(),
        pickup_date=row["pickup_date"],
        delivery=f"{row['delivery_plz']} {row['delivery_city'] or ''}".strip(),
        goods=goods,
        chargeable_text=(
            (weight.explanation.message_de if lang == "de" else weight.explanation.message_en)
            if weight
            else None
        ),
        lines=lines,
        net=Decimal(row["net_amount_eur"]),
        vat_rate=vat_rate,
        vat=Decimal(row["vat_eur"]),
        gross=Decimal(row["gross_amount_eur"]),
        notes=[(w.message_de if lang == "de" else w.message_en) for w in detail.warnings],
        terms=[t.text for t in reference.terms(conn, lang).terms],
        company=company,
        footer=[f for f in footer if f],
    )


def date_text(value: date, lang: str) -> str:
    return _date(value, lang)
