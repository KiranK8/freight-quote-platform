-- V012: ref.distance_cache.road_km is informational (decision 38).
-- Quotes always recalculate road km from straight_km with the DETOUR_FACTOR valid on
-- their price date; road_km is never read for pricing. The column stays: with real road
-- routing (method OSRM, decision 32) it will hold the routed km, which cannot be derived
-- from straight_km.

COMMENT ON COLUMN ref.distance_cache.road_km IS
    'Informational, computed at the time the row was stored: straight km x DETOUR_FACTOR valid then (HAVERSINE), or the routed km (OSRM). Never used for pricing; quotes recalculate road km from straight_km with the factor valid on their price date.';
