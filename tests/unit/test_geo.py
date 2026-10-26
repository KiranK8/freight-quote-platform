"""Unit tests for the geo calculations (no database: a fake repository is used)."""

from datetime import date
from decimal import Decimal

import pytest

from common.rules_schema import load_rules_config
from pricing_engine.geo import (
    METHOD_BAND,
    METHOD_BOTH,
    METHOD_MAP,
    InvalidPostcode,
    UnknownPostcode,
    ZoneBand,
    distance_km,
    haversine_km,
    lookup_plz,
    normalize_plz,
    road_km,
    zone_for,
    zone_for_km,
)


def standard_bands() -> list[ZoneBand]:
    """The STANDARD zone bands valid today, as written in config/business_rules.yaml."""
    versions = load_rules_config().business_rules.zone_bands["STANDARD"].versions
    current = [v for v in versions if v.valid_to is None][0]
    return [ZoneBand(b.zone, b.km_from, b.km_to) for b in current.bands]


# --- haversine and road km ------------------------------------------------------------


def test_haversine_one_degree_on_the_equator():
    # One degree of longitude on the equator = 2 * pi * R / 360 = 111.195 km.
    assert haversine_km(0.0, 0.0, 0.0, 1.0) == Decimal("111.195")


def test_haversine_same_point_is_zero():
    assert haversine_km(53.54, 9.98, 53.54, 9.98) == Decimal("0.000")


def test_haversine_is_symmetric():
    assert haversine_km(53.54, 9.98, 48.13, 11.57) == haversine_km(48.13, 11.57, 53.54, 9.98)


def test_road_km_rounds_half_up_and_applies_minimum():
    factor, minimum = Decimal("1.25"), Decimal("5")
    assert road_km(Decimal("611.262"), factor, minimum) == 764  # 764.0775
    assert road_km(Decimal("100.4"), factor, minimum) == 126  # 125.5 rounds up
    assert road_km(Decimal("1.0"), factor, minimum) == 5  # minimum distance
    assert road_km(Decimal("0"), factor, minimum) == 5


# --- postcode cleaning ---------------------------------------------------------------


@pytest.mark.parametrize("text", ["20457", " 20457 ", "D-20457", "DE-20457", "de-20457"])
def test_normalize_accepts_common_spellings(text):
    result = normalize_plz(text)
    assert result.plz == "20457"
    assert result.corrected is False


def test_normalize_pads_lost_leading_zero_only_when_not_strict():
    result = normalize_plz("1067", strict=False)
    assert result.plz == "01067"
    assert result.corrected is True
    assert "leading zero added" in result.message
    with pytest.raises(InvalidPostcode, match="the postcode is 01067"):
        normalize_plz("1067")


@pytest.mark.parametrize("text", ["2045A", "204570", "123", "", "Hamburg", "D 20457", "20 457"])
def test_normalize_rejects_everything_else(text):
    with pytest.raises(InvalidPostcode):
        normalize_plz(text)


# --- zone band edges -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("km", "zone"),
    [
        (1, 1),
        (100, 1),
        (101, 2),
        (200, 2),
        (201, 3),
        (650, 6),
        (651, 7),
        (800, 7),
        (801, 8),
        (2000, 8),
    ],
)
def test_band_edges_upper_value_belongs_to_the_band(km, zone):
    assert zone_for_km(km, standard_bands()) == zone


def test_zero_km_belongs_to_the_first_zone():
    assert zone_for_km(0, standard_bands()) == 1


# --- relation rule with a fake repository -----------------------------------------------


class FakeRepo:
    """Four postcodes, catchment 20-25, a small zone map and the standard bands."""

    POSTCODES = {
        "20457": ("Hamburg", "20", Decimal("53.54"), Decimal("9.99")),
        "22113": ("Hamburg", "22", Decimal("53.52"), Decimal("10.13")),
        "80331": ("München", "80", Decimal("48.13"), Decimal("11.57")),
        "50667": ("Köln", "50", Decimal("50.94"), Decimal("6.96")),
    }
    AREAS = {("PLZ3", "804"): ("München", Decimal("48.16"), Decimal("11.59"))}

    def __init__(self):
        self.stored = []
        self.cache = {}  # (from, to) -> (straight_km, load_id)
        self.load_id = "load-1"

    def postcode(self, plz):
        if plz not in self.POSTCODES:
            return None
        city, plz2, lat, lon = self.POSTCODES[plz]
        return {
            "primary_city": city,
            "state": None,
            "lat": lat,
            "lon": lon,
            "plz2": plz2,
            "is_island": False,
            "island_surcharge": False,
            "location_accuracy": "EXACT",
            "review_required": False,
            "review_reason": None,
        }

    def area(self, level, area):
        if (level, area) not in self.AREAS:
            return None
        city, lat, lon = self.AREAS[(level, area)]
        return {"main_city": city, "state": "Bayern", "lat": lat, "lon": lon}

    def nearest_postcodes(self, plz, limit):
        return sorted(self.POSTCODES)[:limit]

    def rule_value(self, code, on_date):
        return {"DETOUR_FACTOR": Decimal("1.25"), "MIN_DISTANCE_KM": Decimal("5")}[code]

    def zone_bands(self, tariff_id, on_date):
        return standard_bands()

    def catchment_plz2(self):
        return {"20", "21", "22", "23", "24", "25"}

    def zone_map_zone(self, tariff_id, plz2):
        return {"80": 7, "50": 5, "20": 1, "22": 1}.get(plz2)

    def current_postcode_load(self):
        return self.load_id

    def cached_straight_km(self, from_plz, to_plz, load_id):
        row = self.cache.get((from_plz, to_plz))
        return row[0] if row and row[1] == load_id else None

    def store_distance(self, from_plz, to_plz, straight_km, road_km, load_id):
        self.stored.append((from_plz, to_plz))
        self.cache[(from_plz, to_plz)] = (straight_km, load_id)


def test_one_end_in_catchment_uses_the_zone_map_of_the_other_end():
    result = zone_for(FakeRepo(), "20457", "80331", on_date=date(2026, 6, 1))
    assert (result.zone, result.method, result.decisive_plz2) == (7, METHOD_MAP, "80")


def test_direction_does_not_matter_for_the_map_rule():
    result = zone_for(FakeRepo(), "80331", "20457", on_date=date(2026, 6, 1))
    assert (result.zone, result.method, result.decisive_plz2) == (7, METHOD_MAP, "80")


def test_both_ends_in_catchment_give_zone_1():
    result = zone_for(FakeRepo(), "20457", "22113", on_date=date(2026, 6, 1))
    assert (result.zone, result.method) == (1, METHOD_BOTH)


def test_neither_end_in_catchment_uses_the_distance_band():
    result = zone_for(FakeRepo(), "50667", "80331", on_date=date(2026, 6, 1))
    assert result.method == METHOD_BAND
    assert result.zone == zone_for_km(result.km, standard_bands())


def test_unknown_postcode_falls_back_to_its_area_and_is_not_cached():
    repo = FakeRepo()
    info = lookup_plz(repo, "80499")
    assert (info.accuracy, info.city) == ("PLZ3_CENTROID", "München")
    zone_for(repo, "20457", "80499", on_date=date(2026, 6, 1))
    assert repo.stored == []  # fallback-based distances are not stored


def test_impossible_postcode_raises_with_suggestions():
    with pytest.raises(UnknownPostcode, match="does not exist in Germany") as exc_info:
        lookup_plz(FakeRepo(), "05123")
    assert exc_info.value.suggestions


def test_cache_from_an_older_postcode_load_is_recomputed():
    repo = FakeRepo()
    first = distance_km(repo, "20457", "80331", on_date=date(2026, 6, 1))
    second = distance_km(repo, "20457", "80331", on_date=date(2026, 6, 1))
    assert (first.from_cache, second.from_cache) == (False, True)
    repo.load_id = "load-2"  # a new GeoNames load was built
    third = distance_km(repo, "20457", "80331", on_date=date(2026, 6, 1))
    assert third.from_cache is False
    assert repo.cache[("20457", "80331")][1] == "load-2"  # overwritten with the new load
