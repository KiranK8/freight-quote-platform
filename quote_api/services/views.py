"""Read stored quotes and turn them into the answers of the contract.

Customers and guests (QuoteDetail, QuoteSummary): amounts only once the price was shown
(quote.shown_at set: SHOWN at once, or APPROVED by an analyst); never cost, margin,
history or reason codes (decision 87). Analysts (AnalystQuoteDetail): everything, plus
events and versions. "Latest version" = the highest version of a quote number.
"""

from __future__ import annotations

import hmac
from datetime import date
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row

from common.contracts.errors import MESSAGES, texts
from common.contracts.mapping import GUEST_LINK
from common.contracts.messages import (
    AnalystHistory,
    AnalystQueueItem,
    AnalystQuoteDetail,
    ChargeableWeight,
    DefaultApplied,
    GoodsSummary,
    Line,
    OptionRef,
    QuoteDetail,
    QuoteEventOut,
    QuoteSummary,
    Text,
)
from quote_api.services import line_text
from quote_api.services.line_text import Language

COLUMNS = """
    q.quote_id, q.version, q.status, q.service_level, q.service_type, q.price_date,
    q.issue_date, q.valid_until, q.chargeable_weight_kg, q.net_amount_eur, q.vat_eur,
    q.gross_amount_eur, q.cost_estimate_eur, q.margin_pct, q.shown_at, q.rfq_id,
    q.customer_id, q.contract_id, q.tariff_id, q.zone, q.distance_km, q.price_source,
    q.hist_n, q.hist_p10, q.hist_median, q.hist_p90, q.hist_check, q.decision_reasons,
    q.approved_by, q.approved_at, q.public_token, q.calc_trace, q.created_at,
    r.request_id, r.customer_reference, r.pickup_plz, r.pickup_city, r.pickup_date,
    r.delivery_plz, r.delivery_city, r.user_id, r.response
"""
FROM = "FROM quote.quote AS q JOIN quote.rfq AS r USING (rfq_id)"
ACCEPTABLE = ("SHOWN", "APPROVED")
TOKEN_SELECTOR = 8


def actions(status: str, valid_until: date | None, shown: bool, today: date) -> list[str]:
    """What a customer or guest may do now: accept/decline while SHOWN or APPROVED and
    valid; download PDF/Excel once the price has been shown (decision 120)."""
    out = []
    if status in ACCEPTABLE and valid_until is not None and valid_until >= today:
        out += ["ACCEPT", "DECLINE"]
    if shown:
        out += ["DOWNLOAD_PDF", "DOWNLOAD_XLSX"]
    return out


def _rows(conn: psycopg.Connection, sql: str, params: Any = None) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def latest(conn: psycopg.Connection, quote_no: str, for_update: bool = False) -> dict | None:
    lock = " FOR UPDATE OF q" if for_update else ""
    rows = _rows(
        conn,
        f"SELECT {COLUMNS} {FROM} WHERE q.quote_id = %s ORDER BY q.version DESC LIMIT 1{lock}",
        (quote_no,),
    )
    return rows[0] if rows else None


def by_token(conn: psycopg.Connection, token: str) -> dict | None:
    """The quote version behind a guest link; the token is compared in constant time."""
    if not isinstance(token, str) or len(token) < 32 or len(token) > 100:
        return None
    candidates = _rows(
        conn,
        f"SELECT {COLUMNS} {FROM} WHERE left(q.public_token, {TOKEN_SELECTOR}) = %s "
        "AND q.public_token IS NOT NULL",
        (token[:TOKEN_SELECTOR],),
    )
    found = None
    for row in candidates:
        if hmac.compare_digest(row["public_token"].encode(), token.encode()):
            found = row
    return found


def request_by_token(conn: psycopg.Connection, token: str) -> dict | None:
    """The guest request behind its private link (V028): rfq_id and token, compared in
    constant time after a lookup by the first 8 characters."""
    if not isinstance(token, str) or len(token) < 32 or len(token) > 100:
        return None
    candidates = _rows(
        conn,
        f"SELECT rfq_id, guest_token FROM quote.rfq WHERE left(guest_token, {TOKEN_SELECTOR}) = %s",
        (token[:TOKEN_SELECTOR],),
    )
    found = None
    for row in candidates:
        if hmac.compare_digest(row["guest_token"].encode(), token.encode()):
            found = row
    return found


def request_quotes(conn: psycopg.Connection, rfq_id: int) -> list[dict]:
    """The latest version of every option of a request, in quote number order."""
    return _rows(
        conn,
        f"SELECT DISTINCT ON (q.quote_id) {COLUMNS} {FROM} WHERE q.rfq_id = %s "
        "ORDER BY q.quote_id, q.version DESC",
        (rfq_id,),
    )


def guest_request_link(conn: psycopg.Connection, rfq_id: int) -> str | None:
    row = conn.execute("SELECT guest_token FROM quote.rfq WHERE rfq_id = %s", (rfq_id,)).fetchone()
    return GUEST_LINK.format(token=row[0]) if row and row[0] else None


def lines(conn: psycopg.Connection, quote_id: str, version: int, lang: Language) -> list[Line]:
    """The price lines, texts in the caller's language (line_text.py)."""
    rows = _rows(
        conn,
        "SELECT charge_code, description, basis, rate, quantity, unit, amount_eur AS amount, "
        "vat_rate FROM quote.quote_line WHERE quote_id = %s AND version = %s ORDER BY line_no",
        (quote_id, version),
    )
    return [Line(**r) for r in line_text.localize_lines(conn, rows, lang)]


def siblings(conn: psycopg.Connection, row: dict) -> list[OptionRef]:
    """The other options of the same request (their versions belonging to that request)."""
    rows = _rows(
        conn,
        "SELECT quote_id, version, service_level, status FROM quote.quote "
        "WHERE rfq_id = %s AND quote_id <> %s ORDER BY quote_id",
        (row["rfq_id"], row["quote_id"]),
    )
    return [_ref(r) for r in rows]


def _ref(r: dict) -> OptionRef:
    return OptionRef(
        quote_number=r["quote_id"],
        version=r["version"],
        service_level=r["service_level"],
        status=r["status"],
    )


def _text(code: str) -> Text:
    de, en = texts(code, catalogue=MESSAGES)
    return Text(code=code, message_de=de, message_en=en)


def last_event(conn: psycopg.Connection, quote_id: str, version: int, event: str) -> dict | None:
    rows = _rows(
        conn,
        "SELECT detail FROM quote.quote_event WHERE quote_id = %s AND version = %s "
        "AND event = %s ORDER BY event_id DESC LIMIT 1",
        (quote_id, version, event),
    )
    return rows[0]["detail"] if rows else None


def _messages(conn: psycopg.Connection, row: dict) -> list[Text]:
    status = row["status"]
    if status == "PENDING_APPROVAL":
        return [_text("PRICE_IN_REVIEW")]
    if status == "ACCEPTED":
        return [_text("QUOTE_ACCEPTED_INFO")]
    if status == "DECLINED":
        return [_text("QUOTE_DECLINED_INFO")]
    if status == "EXPIRED":
        return [_text("QUOTE_EXPIRED_INFO")]
    if status == "WITHDRAWN":
        rejected = last_event(conn, row["quote_id"], row["version"], "REJECTED")
        if rejected is None:
            return [_text("QUOTE_WITHDRAWN_INFO")]
        message = rejected.get("customer_message") or ""
        return [
            _text("QUOTE_REJECTED_INFO"),
            Text(code="MESSAGE_FROM_PRICING", message_de=message, message_en=message),
        ]
    if status in ACCEPTABLE:
        return [_text("PRICE_SHOWN")]
    return []


def detail_fields(conn: psycopg.Connection, row: dict, today: date, lang: Language) -> dict:
    shown = row["shown_at"] is not None
    return {
        "quote_number": row["quote_id"],
        "version": row["version"],
        "status": row["status"],
        "service_level": row["service_level"],
        "request_id": row["request_id"],
        "customer_reference": row["customer_reference"],
        "price_date": row["price_date"],
        "issue_date": row["issue_date"],
        "valid_until": row["valid_until"],
        "pickup_plz": row["pickup_plz"],
        "pickup_city": row["pickup_city"],
        "pickup_date": row["pickup_date"],
        "delivery_plz": row["delivery_plz"],
        "delivery_city": row["delivery_city"],
        "chargeable_weight_kg": row["chargeable_weight_kg"],
        "lines": lines(conn, row["quote_id"], row["version"], lang) if shown else [],
        "net_eur": row["net_amount_eur"] if shown else None,
        "vat_eur": row["vat_eur"] if shown else None,
        "gross_eur": row["gross_amount_eur"] if shown else None,
        "allowed_actions": actions(row["status"], row["valid_until"], shown, today),
        "other_options": siblings(conn, row),
        "messages": _messages(conn, row),
        "goods": goods(conn, row["rfq_id"]),
        "chargeable_weight": chargeable_weight(row),
        "defaults_applied": [
            DefaultApplied(**d) for d in (row["response"] or {}).get("defaults_applied", [])
        ],
        "warnings": [Text(**w) for w in (row["response"] or {}).get("warnings", [])],
    }


def goods(conn: psycopg.Connection, rfq_id: int) -> list[GoodsSummary]:
    rows = _rows(
        conn,
        "SELECT quantity, packaging_code AS packaging, description, length_cm, width_cm, "
        "height_cm, total_weight_kg, stackable FROM quote.rfq_line WHERE rfq_id = %s "
        "ORDER BY line_no",
        (rfq_id,),
    )
    return [GoodsSummary(**r) for r in rows]


def _de(value: Decimal, places: int) -> str:
    """German number format with thousands dots: 2400 -> 2.400, 5.76 -> 5,76."""
    text = f"{value:,.{places}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def _en(value: Decimal, places: int) -> str:
    return f"{value:,.{places}f}"


def chargeable_weight(row: dict) -> ChargeableWeight | None:
    """The engine's step 3 figures from the calculation trace, with a sentence in German
    and English (the website shows it as it is; it calculates nothing)."""
    steps = (row.get("calc_trace") or {}).get("steps") or []
    m = next((s for s in steps if s.get("step") == 3), None)
    if m is None:
        return None
    return explain_chargeable(
        *(Decimal(str(m[k])) for k in ("actual_kg", "volume_m3", "volume_kg", "ldm", "ldm_kg")),
        Decimal(str(m["chargeable_kg"])),
    )


def explain_chargeable(
    actual: Decimal,
    volume: Decimal,
    volume_kg: Decimal,
    ldm: Decimal,
    ldm_kg: Decimal,
    chargeable: Decimal,
) -> ChargeableWeight:
    """The three weights, the highest one and a sentence in German and English (also used
    by the measures preview, contract 1.6)."""
    basis = max((("ACTUAL", actual), ("VOLUME", volume_kg), ("LDM", ldm_kg)), key=lambda x: x[1])[0]
    de = (
        f"Frachtpflichtiges Gewicht {_de(chargeable, 0)} kg: das höchste aus Ist-Gewicht "
        f"{_de(actual, 0)} kg, Volumengewicht {_de(volume_kg, 0)} kg ({_de(volume, 2)} m³) "
        f"und Lademetergewicht {_de(ldm_kg, 0)} kg ({_de(ldm, 2)} ldm)."
    )
    en = (
        f"Chargeable weight {_en(chargeable, 0)} kg: the highest of actual weight "
        f"{_en(actual, 0)} kg, volume weight {_en(volume_kg, 0)} kg ({_en(volume, 2)} m³) "
        f"and loading-metre weight {_en(ldm_kg, 0)} kg ({_en(ldm, 2)} ldm)."
    )
    return ChargeableWeight(
        actual_kg=actual,
        volume_m3=volume,
        volume_weight_kg=volume_kg.quantize(Decimal("1")),
        ldm=ldm,
        ldm_weight_kg=ldm_kg.quantize(Decimal("1")),
        chargeable_kg=chargeable,
        basis=basis,
        explanation=Text(code="CHARGEABLE_WEIGHT", message_de=de, message_en=en),
    )


def request_body(conn: psycopg.Connection, row: dict) -> dict:
    """The stored request as a request body (contract 1.5) to pre-fill "change request".
    Sizes are the stored ones (after packaging defaults); a fixed time is kept in notes."""
    r = _rows(conn, "SELECT * FROM quote.rfq WHERE rfq_id = %s", (row["rfq_id"],))[0]
    lines = _rows(
        conn, "SELECT * FROM quote.rfq_line WHERE rfq_id = %s ORDER BY line_no", (row["rfq_id"],)
    )

    def address(prefix: str) -> dict:
        out = {
            "plz": r[f"{prefix}_plz"],
            "city": r[f"{prefix}_city"],
            "company": r[f"{prefix}_company"],
            "street": r[f"{prefix}_street"],
            "country": r[f"{prefix}_country"],
        }
        return {k: v for k, v in out.items() if v is not None}

    pickup = {**address("pickup"), "date": r["pickup_date"].isoformat()}
    if r["pickup_window"]:
        pickup["time_window"] = r["pickup_window"]
    delivery = address("delivery")
    if r["delivery_date"]:
        delivery["date"] = r["delivery_date"].isoformat()
    body = {
        "schema_version": "1.7",
        "request_id": r["request_id"],
        "customer_reference": r["customer_reference"],
        "pickup": pickup,
        "delivery": delivery,
        "service_levels": list(r["requested_service_levels"] or ["STANDARD"]),
        "extras": {
            "tail_lift_pickup": r["tail_lift_pickup"],
            "tail_lift_delivery": r["tail_lift_delivery"],
            "avis": r["avis"],
            "pallet_exchange": r["pallet_exchange"],
        },
        "dedicated_truck": r["dedicated_truck"],
        "temperature_controlled": r["temperature_controlled"],
        "insurance_requested": r["insurance_requested"],
        "notes": r["notes"],
        "terms_accepted": False,
        "lines": [
            {
                k: v
                for k, v in {
                    "quantity": line["quantity"],
                    "packaging": line["packaging_code"],
                    "description": line["description"],
                    "length_cm": line["length_cm"],
                    "width_cm": line["width_cm"],
                    "height_cm": line["height_cm"],
                    "total_weight_kg": line["total_weight_kg"],
                    "stackable": line["stackable"],
                }.items()
                if v is not None
            }
            for line in lines
        ],
    }
    if r["goods_value_eur"] is not None:
        body["goods_value_eur"] = r["goods_value_eur"]
    if r["adr"]:
        body["adr"] = {"un_numbers": list(r["adr_un_numbers"] or [])}
    return body


def detail(conn: psycopg.Connection, row: dict, today: date, lang: Language) -> QuoteDetail:
    return QuoteDetail(**detail_fields(conn, row, today, lang))


def summary(row: dict) -> QuoteSummary:
    return QuoteSummary(
        quote_number=row["quote_id"],
        version=row["version"],
        status=row["status"],
        service_level=row["service_level"],
        customer_reference=row["customer_reference"],
        price_date=row["price_date"],
        valid_until=row["valid_until"],
        pickup_plz=row["pickup_plz"],
        delivery_plz=row["delivery_plz"],
        gross_eur=row["gross_amount_eur"] if row["shown_at"] is not None else None,
    )


def customer_quotes(
    conn: psycopg.Connection, customer_id: str, status: str | None, limit: int, offset: int
) -> tuple[list[QuoteSummary], int]:
    latest_cte = (
        f"WITH latest AS (SELECT DISTINCT ON (q.quote_id) {COLUMNS} {FROM} "
        "WHERE q.customer_id = %(c)s ORDER BY q.quote_id, q.version DESC) "
    )
    params = {"c": customer_id, "s": status, "l": limit, "o": offset}
    where = "WHERE (%(s)s::text IS NULL OR status = %(s)s)"
    total = conn.execute(f"{latest_cte} SELECT count(*) FROM latest {where}", params).fetchone()[0]
    rows = _rows(
        conn,
        f"{latest_cte} SELECT * FROM latest {where} "
        "ORDER BY created_at DESC, quote_id DESC LIMIT %(l)s OFFSET %(o)s",
        params,
    )
    return [summary(r) for r in rows], total


def analyst_summary(conn: psycopg.Connection, today: date, time_zone: str) -> dict:
    """Key figures of the queue (contract 1.6): quotes waiting (latest version
    PENDING_APPROVAL), the oldest one's creation time, the average margin of the waiting
    quotes and the number of quotes approved today (local date)."""
    row = conn.execute(
        "WITH latest AS (SELECT DISTINCT ON (quote_id) status, created_at, margin_pct "
        "FROM quote.quote ORDER BY quote_id, version DESC) "
        "SELECT count(*), min(created_at), avg(margin_pct) FROM latest "
        "WHERE status = 'PENDING_APPROVAL'"
    ).fetchone()
    approved = conn.execute(
        "SELECT count(*) FROM quote.quote "
        "WHERE approved_at IS NOT NULL AND (approved_at AT TIME ZONE %s)::date = %s",
        (time_zone, today),
    ).fetchone()[0]
    avg = row[2].quantize(Decimal("0.1")) if row[2] is not None else None
    return {"waiting": row[0], "oldest": row[1], "approved_today": approved, "avg_margin": avg}


def queue(
    conn: psycopg.Connection, limit: int, offset: int, waited=None
) -> tuple[list[AnalystQueueItem], int]:
    """Oldest first; waited(created_at) gives the working hours waited (worktime.py)."""
    latest_cte = (
        f"WITH latest AS (SELECT DISTINCT ON (q.quote_id) {COLUMNS} {FROM} "
        "ORDER BY q.quote_id, q.version DESC) "
    )
    where = "WHERE status = 'PENDING_APPROVAL'"
    total = conn.execute(f"{latest_cte} SELECT count(*) FROM latest {where}").fetchone()[0]
    rows = _rows(
        conn,
        f"{latest_cte} SELECT * FROM latest {where} "
        "ORDER BY created_at, quote_id LIMIT %(l)s OFFSET %(o)s",
        {"l": limit, "o": offset},
    )
    items = [
        AnalystQueueItem(
            quote_number=r["quote_id"],
            version=r["version"],
            created_at=r["created_at"],
            waiting_working_hours=waited(r["created_at"]) if waited else None,
            customer_id=r["customer_id"],
            service_level=r["service_level"],
            service_type=r["service_type"],
            price_date=r["price_date"],
            issue_date=r["issue_date"],
            valid_until=r["valid_until"],
            gross_eur=r["gross_amount_eur"],
            margin_pct=r["margin_pct"],
            decision_reasons=[x.get("code", "") for x in r["decision_reasons"] or []],
        )
        for r in rows
    ]
    return items, total


def analyst_detail(
    conn: psycopg.Connection, row: dict, today: date, lang: Language
) -> AnalystQuoteDetail:
    base = detail_fields(conn, row, today, lang)
    base.update(
        lines=lines(conn, row["quote_id"], row["version"], lang),
        net_eur=row["net_amount_eur"],
        vat_eur=row["vat_eur"],
        gross_eur=row["gross_amount_eur"],
    )
    steps = (row["calc_trace"] or {}).get("steps") or []
    history = next((s for s in steps if s.get("step") == 15), {})
    value = history.get("value")
    events = _rows(
        conn,
        "SELECT event, at, user_id, detail FROM quote.quote_event WHERE quote_id = %s "
        "ORDER BY event_id",
        (row["quote_id"],),
    )
    versions = _rows(
        conn,
        "SELECT quote_id, version, service_level, status FROM quote.quote WHERE quote_id = %s "
        "ORDER BY version",
        (row["quote_id"],),
    )
    policy = conn.execute(
        "SELECT min_margin_pct FROM ref.margin_policy WHERE service_type = %s "
        "AND valid_from <= %s ORDER BY valid_from DESC LIMIT 1",
        (row["service_type"], row["price_date"]),
    ).fetchone()
    return AnalystQuoteDetail(
        **base,
        customer_id=row["customer_id"],
        service_type=row["service_type"],
        contract_id=row["contract_id"],
        tariff_id=row["tariff_id"],
        zone=row["zone"],
        distance_km=row["distance_km"],
        price_source=row["price_source"],
        cost_eur=row["cost_estimate_eur"],
        margin_pct=row["margin_pct"],
        min_margin_pct=policy[0] if policy else None,
        history=AnalystHistory(
            verdict=row["hist_check"],
            scope=history.get("scope"),
            compared=history.get("compared"),
            band_code=history.get("band_code"),
            value=None if value is None else round(Decimal(str(value)), 4),
            n=row["hist_n"],
            p10=row["hist_p10"],
            median=row["hist_median"],
            p90=row["hist_p90"],
        ),
        decision_reasons=[
            Text(
                code=x.get("code", ""),
                message_de=x.get("message", ""),
                message_en=x.get("message", ""),
            )
            for x in row["decision_reasons"] or []
        ],
        approved_by=row["approved_by"],
        approved_at=row["approved_at"],
        events=[QuoteEventOut(**e) for e in events],
        versions=[_ref(v) for v in versions],
    )
