"""Step 5: distance, zone, island ends and the postcode review rule.

docs/pricing_rules.md, step 5. Distance and zone are calculated by the phase 4 geo
module when the snapshot is loaded (reference.load_geography); this step reads them and
decides which locations need a person to look at the quote:
  review_required (postcode_exception)          -> POSTCODE_REVIEW_REQUIRED
  location PLZ2_CENTROID                         -> POSTCODE_PLZ2_CENTROID
  location PLZ3_CENTROID and road km within
  REVIEW_ZONE_EDGE_KM of a zone band edge        -> POSTCODE_PLZ3_NEAR_ZONE_EDGE
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from pricing_engine.models import EngineMessage
from pricing_engine.reference import Geography, Location, ReferenceSnapshot, ZoneBand


def zone_edges(bands: Sequence[ZoneBand]) -> list[int]:
    """Road km where one zone ends and the next begins (100, 200, ..., 800)."""
    return sorted({b.km_to for b in bands if b.km_to is not None})


def near_zone_edge(km: int, bands: Sequence[ZoneBand], edge_km: Decimal) -> int | None:
    """The zone edge within edge_km of km, or None."""
    for edge in zone_edges(bands):
        if abs(km - edge) <= edge_km:
            return edge
    return None


def island_ends(geo: Geography) -> int:
    """Number of ends (0, 1 or 2) on an island that carries the island surcharge."""
    return sum(1 for loc in (geo.start, geo.end) if loc is not None and loc.island_surcharge)


def review_reasons(geo: Geography, snap: ReferenceSnapshot) -> list[EngineMessage]:
    reasons: list[EngineMessage] = []
    ends: list[tuple[str, Location]] = [("pickup", geo.start), ("delivery", geo.end)]  # type: ignore[list-item]
    for role, loc in ends:
        if loc.review_required:
            reasons.append(
                EngineMessage(
                    code="POSTCODE_REVIEW_REQUIRED",
                    message=f"{role} postcode {loc.plz} is on the exception list "
                    f"({loc.review_reason}); always reviewed",
                    step=5,
                )
            )
        if loc.accuracy == "PLZ2_CENTROID":
            reasons.append(
                EngineMessage(
                    code="POSTCODE_PLZ2_CENTROID",
                    message=f"{role} postcode {loc.plz} is located only by its area "
                    f"{loc.plz2} centre; distance and zone may be wrong",
                    step=5,
                )
            )
        if loc.accuracy == "PLZ3_CENTROID" and geo.road_km is not None:
            edge = near_zone_edge(geo.road_km, snap.zone_bands, snap.rule("REVIEW_ZONE_EDGE_KM"))
            if edge is not None:
                reasons.append(
                    EngineMessage(
                        code="POSTCODE_PLZ3_NEAR_ZONE_EDGE",
                        message=f"{role} postcode {loc.plz} is located by its PLZ3 area centre "
                        f"and {geo.road_km} km is within {snap.rule('REVIEW_ZONE_EDGE_KM')} km "
                        f"of the zone edge at {edge} km",
                        step=5,
                    )
                )
    return reasons
