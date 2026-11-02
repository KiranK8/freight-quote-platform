"""Measures preview for the request form (contract 1.6): volume, loading metres, chargeable
weight, the shipment type the engine would choose and the route - never a price.

The figures come from the pricing engine's own steps 3 and 4 (measure.measure_goods,
service_type.choose) with the rules valid today, so the truck graphic and the route map
on the website show exactly what the quote will be based on. The goods are checked with
the same rules as a real request (validation.validate_lines); without goods lines only the
route is answered.
"""

from __future__ import annotations

from datetime import date

import psycopg

from common.contracts.messages import (
    PreviewLine,
    PreviewMeasures,
    PreviewMeasuresBody,
    PreviewRoute,
    RoutePoint,
)
from common.contracts.validation import Located, context_from_snapshot, validate_lines
from pricing_engine import geo, measure, service_type
from pricing_engine.models import GoodsLine
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.errors import ApiError
from quote_api.services.views import explain_chargeable


def _engine_lines(body: PreviewMeasuresBody, packaging: dict) -> list[GoodsLine]:
    """The goods lines with the packaging defaults filled in (as for a real request)."""
    out = []
    for line in body.lines:
        pack = packaging[line.packaging]
        stackable = pack.default_stackable if line.stackable is None else line.stackable
        out.append(
            GoodsLine(
                quantity=line.quantity,
                packaging_code=line.packaging,
                length_cm=line.length_cm if line.length_cm is not None else pack.length_cm,
                width_cm=line.width_cm if line.width_cm is not None else pack.width_cm,
                height_cm=line.height_cm if line.height_cm is not None else pack.max_height_cm,
                weight_per_unit_kg=line.weight_per_unit_kg,
                total_weight_kg=line.total_weight_kg,
                stackable=stackable,
            )
        )
    return out


def _route(conn: psycopg.Connection, body: PreviewMeasuresBody, today: date) -> PreviewRoute | None:
    """Both points and the road km; None while a postcode is missing, invalid or unknown
    (the form shows its own postcode message, the preview stays quiet)."""
    if not body.pickup_plz or not body.delivery_plz:
        return None
    repo = geo.DbGeoRepository(conn)
    try:
        points = [geo.lookup_plz(repo, p) for p in (body.pickup_plz, body.delivery_plz)]
        km = geo.distance_km(repo, points[0].plz, points[1].plz, today).km
    except (geo.InvalidPostcode, geo.UnknownPostcode):
        return None
    start, end = (
        RoutePoint(plz=p.plz, city=p.city, lat=p.lat, lon=p.lon, location_accuracy=p.accuracy)
        for p in points
    )
    return PreviewRoute(pickup=start, delivery=end, road_km=km)


def measures(
    conn: psycopg.Connection,
    body: PreviewMeasuresBody,
    today: date,
    cache: BuildAwareSnapshotCache,
) -> PreviewMeasures:
    snap = cache.get(conn, today, today)
    if not body.lines:  # route only: the map is shown before the goods are entered
        return PreviewMeasures(
            lines=[],
            chargeable_weight=None,
            service_type=None,
            truck_ldm=snap.rule("TRUCK_LDM"),
            route=_route(conn, body, today),
        )
    ctx = context_from_snapshot(snap, today, lambda _plz: Located(ok=True))
    errors = validate_lines(body.lines, ctx)
    if errors:
        raise ApiError(422, errors[0].code, errors[0].field, errors=errors)
    lines = _engine_lines(body, ctx.packaging)
    m = measure.measure_goods(lines, snap)
    choice = service_type.choose(m, body.dedicated_truck, snap)
    return PreviewMeasures(
        lines=[
            PreviewLine(
                quantity=x.quantity,
                packaging=x.packaging_code,
                length_cm=x.length_cm,
                width_cm=x.width_cm,
                stackable=x.stackable,
                ldm=measure.line_ldm(x, snap).quantize(measure.LDM),
            )
            for x in lines
        ],
        chargeable_weight=explain_chargeable(
            m.actual_kg, m.volume_m3, m.volume_kg, m.ldm, m.ldm_kg, m.raw_chargeable_kg
        ),
        service_type=choice.service_type,
        truck_ldm=snap.rule("TRUCK_LDM"),
        route=_route(conn, body, today),
    )
