"""Geography for pricing: postcodes, distances and tariff zones.

Pure calculation functions (no database) come first. The postcode, distance and zone
functions take a GeoRepository: DbGeoRepository reads the database (as api_user, see
connect_api), unit tests pass a small fake. Every business value (detour factor,
minimum distance, zone bands) comes from the rules valid on the given date.

Usage:
    with connect_api() as conn:
        repo = DbGeoRepository(conn)
        zone_for(repo, "20457", "80331")   # ZoneResult(zone=7, method="MAP_FROM_DEPOT", ...)
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from common.config import load_env
from common.db import connect

# Mean Earth radius (IUGG), in km.
EARTH_RADIUS_KM = 6371.0088


# --- pure calculations ---------------------------------------------------------------


@dataclass(frozen=True)
class ZoneBand:
    """A zone covers road km over km_from up to and including km_to: (km_from, km_to]."""

    zone: int
    km_from: int
    km_to: int | None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> Decimal:
    """Straight-line distance over the Earth's surface in km, to three decimals."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    km = 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))
    return Decimal(str(km)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def road_km(straight_km: Decimal, detour_factor: Decimal, min_distance_km: Decimal) -> int:
    """Road km = straight km x detour factor, rounded half-up to whole km, at least the minimum."""
    km = (straight_km * detour_factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(max(km, min_distance_km.quantize(Decimal("1"), rounding=ROUND_HALF_UP)))


def zone_for_km(km: int, bands: Sequence[ZoneBand]) -> int:
    """Zone whose band contains km: km_from < km <= km_to (km_to empty = no upper limit)."""
    for band in bands:
        if km > band.km_from and (band.km_to is None or km <= band.km_to):
            return band.zone
    # 0 km lies in no band (bands start "over 0"); it belongs to the first zone.
    if bands and km <= bands[0].km_from:
        return bands[0].zone
    raise ValueError(f"no zone band contains {km} km")


# --- postcodes -----------------------------------------------------------------------


class InvalidPostcode(ValueError):
    """The text is not a German postcode (wrong format)."""


class UnknownPostcode(LookupError):
    """A well-formed postcode whose area does not exist in Germany."""

    def __init__(self, plz: str, suggestions: Sequence[str]):
        self.plz = plz
        self.suggestions = list(suggestions)
        hint = f"; nearest existing postcodes: {', '.join(self.suggestions)}" if suggestions else ""
        super().__init__(f"postcode {plz} does not exist in Germany{hint}")


@dataclass(frozen=True)
class NormalizedPlz:
    plz: str
    corrected: bool  # True if a lost leading zero was added
    message: str | None = None


def normalize_plz(text: str, strict: bool = True) -> NormalizedPlz:
    """Clean a postcode typed by a user or read from a file.

    Accepts "20457", " 20457 ", "D-20457" and "DE-20457". With strict=False a postcode
    with 4 digits gets its lost leading zero back ("1067" -> "01067", a typical Excel
    problem) and the result says so. Everything else raises InvalidPostcode.
    """
    if not isinstance(text, str):
        raise InvalidPostcode(f"postcode must be text, got {type(text).__name__}")
    match = re.match(r"(?:DE?-)?([0-9]+)\Z", text.strip(), flags=re.IGNORECASE)
    if not match:
        raise InvalidPostcode(
            f"'{text}' is not a German postcode: expected 5 digits, optionally with D- or DE- "
            "in front (e.g. 20457 or D-20457)"
        )
    digits = match.group(1)
    if len(digits) == 5:
        return NormalizedPlz(digits, corrected=False)
    if len(digits) == 4:
        padded = "0" + digits
        if strict:
            raise InvalidPostcode(
                f"'{text}' has 4 digits; if a leading zero was lost (for example in Excel), "
                f"the postcode is {padded}"
            )
        return NormalizedPlz(
            padded, corrected=True, message=f"'{text}' had 4 digits: leading zero added ({padded})"
        )
    raise InvalidPostcode(f"'{text}' has {len(digits)} digits; German postcodes have 5")


ACCURACY_EXACT = "EXACT"
ACCURACY_PLZ3 = "PLZ3_CENTROID"
ACCURACY_PLZ2 = "PLZ2_CENTROID"


@dataclass(frozen=True)
class PostalInfo:
    plz: str
    city: str
    state: str | None
    lat: Decimal
    lon: Decimal
    plz2: str
    is_island: bool
    island_surcharge: bool
    accuracy: str  # EXACT, PLZ3_CENTROID or PLZ2_CENTROID
    review_required: bool = False  # never an automatic quote (seed postcode_exception)
    review_reason: str | None = None


@dataclass(frozen=True)
class DistanceResult:
    km: int  # road km
    method: str  # HAVERSINE
    from_cache: bool
    straight_km: Decimal


METHOD_MAP = "MAP_FROM_DEPOT"
METHOD_BOTH = "BOTH_IN_CATCHMENT"
METHOD_BAND = "DISTANCE_BAND"


@dataclass(frozen=True)
class ZoneResult:
    zone: int
    method: str  # MAP_FROM_DEPOT, BOTH_IN_CATCHMENT or DISTANCE_BAND
    km: int  # road km of the shipment (information)
    decisive_plz2: str | None  # area whose zone map entry decided (MAP_FROM_DEPOT)


class GeoRepository(Protocol):
    """Data the geo functions need; the database version is DbGeoRepository."""

    def postcode(self, plz: str) -> dict | None: ...
    def area(self, level: str, area: str) -> dict | None: ...
    def nearest_postcodes(self, plz: str, limit: int) -> list[str]: ...
    def rule_value(self, code: str, on_date: date) -> Decimal: ...
    def zone_bands(self, tariff_id: str, on_date: date) -> list[ZoneBand]: ...
    def catchment_plz2(self) -> set[str]: ...
    def zone_map_zone(self, tariff_id: str, plz2: str) -> int | None: ...
    def current_postcode_load(self) -> UUID | None: ...
    def cached_straight_km(self, from_plz: str, to_plz: str, load_id: UUID) -> Decimal | None: ...
    def store_distance(
        self, from_plz: str, to_plz: str, straight_km: Decimal, road_km: int, load_id: UUID
    ) -> None: ...


def lookup_plz(repo: GeoRepository, plz: str) -> PostalInfo:
    """Location and flags of a postcode; unknown postcodes fall back to their area centroid.

    Order: the postcode itself (accuracy from ref.postal_code: EXACT, or an area centre
    for a postcode without located places), then for postcodes missing in GeoNames its
    PLZ3 area (PLZ3_CENTROID) or PLZ2 area (PLZ2_CENTROID). If even the PLZ2 area does not
    exist, UnknownPostcode is raised with the nearest existing postcodes as suggestions.
    review_required marks postcodes that never get an automatic quote (checked in phase 7).
    """
    plz = normalize_plz(plz).plz
    row = repo.postcode(plz)
    if row is not None:
        return PostalInfo(
            plz=plz,
            city=row["primary_city"],
            state=row["state"],
            lat=row["lat"],
            lon=row["lon"],
            plz2=row["plz2"],
            is_island=row["is_island"],
            island_surcharge=row["island_surcharge"],
            # A known postcode without located places has an area centre (decision 39).
            accuracy=row["location_accuracy"],
            review_required=row["review_required"],
            review_reason=row["review_reason"],
        )
    for level, length, accuracy in (("PLZ3", 3, ACCURACY_PLZ3), ("PLZ2", 2, ACCURACY_PLZ2)):
        area = repo.area(level, plz[:length])
        if area is not None:
            return PostalInfo(
                plz=plz,
                city=area["main_city"],
                state=area["state"],
                lat=area["lat"],
                lon=area["lon"],
                plz2=plz[:2],
                is_island=False,
                island_surcharge=False,
                accuracy=accuracy,
            )
    raise UnknownPostcode(plz, repo.nearest_postcodes(plz, 3))


def distance_km(
    repo: GeoRepository, from_plz: str, to_plz: str, on_date: date | None = None
) -> DistanceResult:
    """Road km between two postcodes with the rules valid on on_date (default today).

    The straight km is read from ref.distance_cache if it was computed from the current
    postcode load (ref.postal_code_source); otherwise it is calculated and stored,
    overwriting a row from an older load. Distances based on a fallback location are
    calculated but not stored.
    """
    on_date = on_date or date.today()
    start, end = lookup_plz(repo, from_plz), lookup_plz(repo, to_plz)
    load_id = repo.current_postcode_load()
    if load_id is None:
        raise LookupError("ref.postal_code_source names no postcode load; run dbt build")
    straight = repo.cached_straight_km(start.plz, end.plz, load_id)
    from_cache = straight is not None
    if straight is None:
        straight = haversine_km(float(start.lat), float(start.lon), float(end.lat), float(end.lon))
    km = road_km(
        straight,
        repo.rule_value("DETOUR_FACTOR", on_date),
        repo.rule_value("MIN_DISTANCE_KM", on_date),
    )
    exact = start.accuracy == ACCURACY_EXACT and end.accuracy == ACCURACY_EXACT
    if not from_cache and exact:
        repo.store_distance(start.plz, end.plz, straight, km, load_id)
    return DistanceResult(km=km, method="HAVERSINE", from_cache=from_cache, straight_km=straight)


def zone_for(
    repo: GeoRepository,
    from_plz: str,
    to_plz: str,
    tariff_id: str = "STANDARD",
    on_date: date | None = None,
) -> ZoneResult:
    """Tariff zone of a shipment (relation rule, decision 35).

    Exactly one end in the depot catchment: zone of the other end's area in the zone map.
    Both ends in the catchment: the first zone. Neither: zone of the shipment's road km.
    """
    on_date = on_date or date.today()
    start, end = lookup_plz(repo, from_plz), lookup_plz(repo, to_plz)
    km = distance_km(repo, start.plz, end.plz, on_date).km
    bands = repo.zone_bands(tariff_id, on_date)
    if not bands:
        raise LookupError(f"no zone bands of tariff {tariff_id} valid on {on_date}")
    catchment = repo.catchment_plz2()
    start_in, end_in = start.plz2 in catchment, end.plz2 in catchment

    if start_in and end_in:
        return ZoneResult(bands[0].zone, METHOD_BOTH, km, None)
    if start_in or end_in:
        other = end if start_in else start
        zone = repo.zone_map_zone(tariff_id, other.plz2)
        if zone is None:
            raise LookupError(f"area {other.plz2} is missing in the zone map of {tariff_id}")
        return ZoneResult(zone, METHOD_MAP, km, other.plz2)
    return ZoneResult(zone_for_km(km, bands), METHOD_BAND, km, None)


# --- database access ---------------------------------------------------------------------


class DbGeoRepository:
    """GeoRepository on the project database (connect as api_user)."""

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def _one(self, query: str, params: tuple) -> dict | None:
        with self.conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(query, params).fetchone()

    def postcode(self, plz: str) -> dict | None:
        return self._one(
            "SELECT primary_city, state, lat, lon, plz2, is_island, island_surcharge, "
            "location_accuracy, review_required, review_reason "
            "FROM ref.postal_code WHERE plz = %s",
            (plz,),
        )

    def area(self, level: str, area: str) -> dict | None:
        return self._one(
            "SELECT c.lat, c.lon, c.main_city, "
            "(SELECT mode() WITHIN GROUP (ORDER BY p.state) FROM ref.postal_code AS p "
            " WHERE left(p.plz, length(c.area)) = c.area) AS state "
            "FROM ref.plz_area_centroid AS c WHERE c.level = %s AND c.area = %s",
            (level, area),
        )

    def nearest_postcodes(self, plz: str, limit: int) -> list[str]:
        rows = self.conn.execute(
            "SELECT plz FROM ref.postal_code ORDER BY abs(plz::int - %s::int), plz LIMIT %s",
            (plz, limit),
        ).fetchall()
        return [r[0] for r in rows]

    def rule_value(self, code: str, on_date: date) -> Decimal:
        row = self.conn.execute(
            "SELECT value FROM ref.conversion_rule WHERE rule_code = %s AND valid_from <= %s "
            "AND (valid_to IS NULL OR %s < valid_to) ORDER BY valid_from DESC LIMIT 1",
            (code, on_date, on_date),
        ).fetchone()
        if row is None:
            raise LookupError(f"no value of {code} valid on {on_date}")
        return row[0]

    def zone_bands(self, tariff_id: str, on_date: date) -> list[ZoneBand]:
        rows = self.conn.execute(
            "SELECT zone, km_from, km_to FROM ref.zone_band WHERE tariff_id = %s "
            "AND valid_from <= %s AND (valid_to IS NULL OR %s < valid_to) ORDER BY zone",
            (tariff_id, on_date, on_date),
        ).fetchall()
        return [ZoneBand(*r) for r in rows]

    def catchment_plz2(self) -> set[str]:
        return {r[0] for r in self.conn.execute("SELECT plz2 FROM ref.depot_coverage").fetchall()}

    def zone_map_zone(self, tariff_id: str, plz2: str) -> int | None:
        row = self.conn.execute(
            "SELECT zone FROM ref.tariff_zone_map WHERE tariff_id = %s "
            "AND %s BETWEEN plz2_from AND plz2_to",
            (tariff_id, plz2),
        ).fetchone()
        return row[0] if row else None

    def current_postcode_load(self) -> UUID | None:
        row = self.conn.execute("SELECT load_id FROM ref.postal_code_source").fetchone()
        return row[0] if row else None

    def cached_straight_km(self, from_plz: str, to_plz: str, load_id: UUID) -> Decimal | None:
        # Only a row computed from the current postcode load counts as a hit.
        row = self.conn.execute(
            "SELECT straight_km FROM ref.distance_cache "
            "WHERE from_plz = %s AND to_plz = %s AND straight_km IS NOT NULL "
            "AND postcode_load_id = %s",
            (from_plz, to_plz, load_id),
        ).fetchone()
        return row[0] if row else None

    def store_distance(
        self, from_plz: str, to_plz: str, straight_km: Decimal, road_km: int, load_id: UUID
    ) -> None:
        # A row from an older postcode load is overwritten. Two requests computing the same
        # pair from the same load at once: the second one changes nothing.
        self.conn.execute(
            "INSERT INTO ref.distance_cache "
            "(from_plz, to_plz, road_km, straight_km, method, postcode_load_id) "
            "VALUES (%s, %s, %s, %s, 'HAVERSINE', %s) "
            "ON CONFLICT (from_plz, to_plz) DO UPDATE SET "
            "road_km = EXCLUDED.road_km, straight_km = EXCLUDED.straight_km, "
            "method = EXCLUDED.method, postcode_load_id = EXCLUDED.postcode_load_id, "
            "computed_at = now() "
            "WHERE ref.distance_cache.postcode_load_id "
            "IS DISTINCT FROM EXCLUDED.postcode_load_id",
            (from_plz, to_plz, road_km, straight_km, load_id),
        )


def connect_api() -> psycopg.Connection:
    """Connection as api_user, the user the pricing engine and the API work with."""
    env = load_env()
    return connect(user="api_user", password=env["API_PASSWORD"], autocommit=True)
