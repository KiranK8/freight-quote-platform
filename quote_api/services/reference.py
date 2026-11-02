"""Reference data for the request form: postcode lookup and form options.

Everything comes from the ref tables (names DE/EN, packaging sizes) and the rules
(PICKUP_LEAD_WORKING_DAYS, PICKUP_MAX_DAYS_AHEAD) valid today - nothing is fixed in code
except the four extras the request body knows.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import psycopg

from common.contracts.errors import DECLINE_REASONS
from common.contracts.messages import (
    CodeName,
    CompanyProfile,
    FormOptions,
    PackagingOption,
    PickupDates,
    PostcodeInfo,
    QuoteTerms,
    ServiceLevelOption,
    ServiceTypeLimit,
    TermItem,
)
from common.contracts.validation import add_working_days, is_working_day
from pricing_engine import geo
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.errors import ApiError

EXTRAS = ("TAIL_LIFT_PICKUP", "TAIL_LIFT_DELIVERY", "AVIS", "PALLET_EXCHANGE")
LEVEL_ORDER = ("STANDARD", "EXPRESS", "FIXED_DAY", "FIXED_TIME")  # order on the form


def postcode(conn: psycopg.Connection, plz: str) -> PostcodeInfo:
    try:
        info = geo.lookup_plz(geo.DbGeoRepository(conn), plz)
    except geo.InvalidPostcode:
        raise ApiError(422, "POSTCODE_INVALID", "path.plz") from None
    except geo.UnknownPostcode:
        raise ApiError(404, "POSTCODE_UNKNOWN", "path.plz") from None
    row = conn.execute(
        "SELECT all_places FROM ref.postal_code WHERE plz = %s", (info.plz,)
    ).fetchone()
    others = sorted(set(row[0] or []) - {info.city}) if row and info.accuracy == "EXACT" else []
    places = [info.city, *others]  # the main town first
    return PostcodeInfo(
        plz=info.plz,
        city=info.city,
        state=info.state,
        location_accuracy=info.accuracy,
        places=places,
    )


def form_options(
    conn: psycopg.Connection,
    today: date,
    cache: BuildAwareSnapshotCache,
    review_target_hours: Decimal | None = None,
) -> FormOptions:
    snap = cache.get(conn, today, today)
    lead = int(snap.rule("PICKUP_LEAD_WORKING_DAYS"))
    ahead = int(snap.rule("PICKUP_MAX_DAYS_AHEAD"))
    levels = conn.execute(
        "SELECT code, name_de, name_en, transit_days FROM ref.service_level "
        "ORDER BY array_position(%s::text[], code), code",
        (list(LEVEL_ORDER),),
    ).fetchall()
    packaging = conn.execute(
        "SELECT code, name_de, name_en, length_cm, width_cm, max_height_cm, default_stackable "
        "FROM ref.packaging_type ORDER BY code"
    ).fetchall()
    extras = conn.execute(
        "SELECT charge_code, name_de, name_en FROM ref.charge_type WHERE charge_code = ANY(%s) "
        "ORDER BY sort_order",
        (list(EXTRAS),),
    ).fetchall()
    return FormOptions(
        today=today,
        # national holidays only: the pickup state is not known before the postcode
        earliest_pickup_date=add_working_days(today, lead, None),
        latest_pickup_date=today + timedelta(days=ahead),
        service_levels=[
            ServiceLevelOption(code=c, name_de=d, name_en=e, transit_days=n)
            for c, d, e, n in levels
        ],
        packaging=[
            PackagingOption(
                code=c,
                name_de=d,
                name_en=e,
                length_cm=length,
                width_cm=width,
                max_height_cm=height,
                default_stackable=stack,
                dimensions_required=length is None or width is None,
            )
            for c, d, e, length, width, height, stack in packaging
        ],
        extras=[CodeName(code=c, name_de=d, name_en=e) for c, d, e in extras],
        decline_reasons=[
            CodeName(code=c, name_de=d, name_en=e) for c, (d, e) in DECLINE_REASONS.items()
        ],
        service_types=[
            ServiceTypeLimit(
                service_type=r.service_type,
                max_chargeable_kg=r.max_chargeable_kg,
                max_ldm=r.max_ldm,
                priority=r.priority,
            )
            for r in sorted(snap.service_type_rules, key=lambda r: r.priority)
        ],
        quote_validity_days=int(snap.setting("validity_days")),
        review_target_hours=review_target_hours,
    )


def company(conn: psycopg.Connection, today: date) -> CompanyProfile:
    """The public company profile valid today (no bank details)."""
    row = conn.execute(
        "SELECT name, street, plz, city, country, phone, email, website, vat_id, "
        "register_court, register_no, managing_director FROM ref.company_profile "
        "WHERE valid_from <= %s ORDER BY valid_from DESC LIMIT 1",
        (today,),
    ).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND")
    keys = ("name", "street", "plz", "city", "country", "phone", "email", "website", "vat_id",
            "register_court", "register_no", "managing_director")  # fmt: skip
    return CompanyProfile(
        **{k: (str(v).strip() if v is not None else None) for k, v in zip(keys, row, strict=True)}
    )


def terms(conn: psycopg.Connection, language: str) -> QuoteTerms:
    rows = conn.execute(
        "SELECT term_no, text FROM ref.quote_terms WHERE language = %s ORDER BY term_no",
        (language,),
    ).fetchall()
    return QuoteTerms(language=language, terms=[TermItem(no=n, text=t) for n, t in rows])


def pickup_dates(
    conn: psycopg.Connection, today: date, cache: BuildAwareSnapshotCache, plz: str | None
) -> PickupDates:
    """Every day a pickup may be requested on: from the earliest pickup day (lead working
    days) to today + PICKUP_MAX_DAYS_AHEAD, working days of the pickup's federal state
    (national holidays when no postcode is given). The same rules as validate_body."""
    state = None
    if plz:
        state = postcode(conn, plz).state
    snap = cache.get(conn, today, today)
    earliest = add_working_days(today, int(snap.rule("PICKUP_LEAD_WORKING_DAYS")), state)
    latest = today + timedelta(days=int(snap.rule("PICKUP_MAX_DAYS_AHEAD")))
    days, day = [], earliest
    while day <= latest:
        if is_working_day(day, state):
            days.append(day)
        day += timedelta(days=1)
    return PickupDates(
        today=today, plz=plz, state=state, earliest=earliest, latest=latest, dates=days
    )
