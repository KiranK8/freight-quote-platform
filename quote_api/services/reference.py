"""Reference data for the request form: postcode lookup and form options.

Everything comes from the ref tables (names DE/EN, packaging sizes) and the rules
(PICKUP_LEAD_WORKING_DAYS, PICKUP_MAX_DAYS_AHEAD) valid today - nothing is fixed in code
except the four extras the request body knows.
"""

from __future__ import annotations

from datetime import date, timedelta

import psycopg

from common.contracts.errors import DECLINE_REASONS
from common.contracts.messages import CodeName, FormOptions, PackagingOption, PostcodeInfo
from common.contracts.validation import add_working_days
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
    return PostcodeInfo(
        plz=info.plz, city=info.city, state=info.state, location_accuracy=info.accuracy
    )


def form_options(
    conn: psycopg.Connection, today: date, cache: BuildAwareSnapshotCache
) -> FormOptions:
    snap = cache.get(conn, today, today)
    lead = int(snap.rule("PICKUP_LEAD_WORKING_DAYS"))
    ahead = int(snap.rule("PICKUP_MAX_DAYS_AHEAD"))
    levels = conn.execute(
        "SELECT code, name_de, name_en FROM ref.service_level "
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
        service_levels=[CodeName(code=c, name_de=d, name_en=e) for c, d, e in levels],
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
    )
