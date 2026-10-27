"""Reference data the generator needs, read once from the database (as admin).

Postcodes are restricted to location_accuracy EXACT and review_required false, so every
generated address is a real, well-located postcode. Business rules are read as valid on
the reference date; their versions start on 2024-01-01 (decision 54), so the same values
are valid on every shipment date (checked by tests/synthetic/test_generator_versions.py).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from common.db import connect
from data_generator.common import PROJECT_ROOT
from pricing_engine.geo import ZoneBand

ZONE_MAP_SEED = PROJECT_ROOT / "dbt_project" / "seeds" / "tariff_zone_map.csv"
COMPANY_FILE = PROJECT_ROOT / "config" / "company.yaml"


@dataclass(frozen=True)
class PostcodeInfo:
    plz: str
    city: str
    state: str | None
    plz2: str
    lat: Decimal
    lon: Decimal
    is_island: bool
    island_surcharge: bool


@dataclass(frozen=True)
class Packaging:
    code: str
    length_cm: Decimal | None
    width_cm: Decimal | None
    max_height_cm: Decimal | None
    tare_kg: Decimal | None
    default_stackable: bool
    counts_as_pallet: bool


@dataclass
class Reference:
    postcodes: dict[str, PostcodeInfo]
    known_plz: set[str]
    zone_map: dict[str, int]
    zone_map_rows: list[dict[str, str]]
    zone_bands: list[ZoneBand]
    catchment: list[str]
    rules: dict[str, Decimal]
    service_rules: list[tuple[str, Decimal, Decimal, int]]
    history: dict[str, Any]
    history_bands: dict[str, list[tuple[str, str, Decimal, Decimal | None]]]
    packaging: dict[str, Packaging]
    organisation_names: set[str]
    company: dict[str, Any]
    postcode_file_hash: str

    def plz_by_area(self) -> dict[str, list[str]]:
        areas: dict[str, list[str]] = {}
        for plz in sorted(self.postcodes):
            areas.setdefault(plz[:2], []).append(plz)
        return areas


def _rows(conn, query: str, params: tuple = ()) -> list[tuple]:
    return conn.execute(query, params).fetchall()


def load_reference(reference_date: date) -> Reference:
    with connect(autocommit=True) as conn:
        postcodes = {
            r[0]: PostcodeInfo(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7])
            for r in _rows(
                conn,
                "SELECT plz, primary_city, state, plz2, lat, lon, is_island, island_surcharge "
                "FROM ref.postal_code WHERE location_accuracy = 'EXACT' "
                "AND NOT review_required ORDER BY plz",
            )
        }
        known = {r[0] for r in _rows(conn, "SELECT plz FROM ref.postal_code")}
        zone_map = {
            r[0]: r[1]
            for r in _rows(
                conn,
                "SELECT plz2_from, zone FROM ref.tariff_zone_map WHERE tariff_id = 'STANDARD' "
                "AND plz2_from = plz2_to ORDER BY plz2_from",
            )
        }
        valid = "valid_from <= %s AND (valid_to IS NULL OR %s < valid_to)"
        bands = [
            ZoneBand(*r)
            for r in _rows(
                conn,
                f"SELECT zone, km_from, km_to FROM ref.zone_band WHERE tariff_id = 'STANDARD' "
                f"AND {valid} ORDER BY zone",
                (reference_date, reference_date),
            )
        ]
        catchment = [r[0] for r in _rows(conn, "SELECT plz2 FROM ref.depot_coverage ORDER BY plz2")]
        rules = {
            r[0]: r[1]
            for r in _rows(
                conn,
                f"SELECT rule_code, value FROM ref.conversion_rule WHERE {valid}",
                (reference_date, reference_date),
            )
        }
        service_rules = [
            (r[0], r[1], r[2], r[3])
            for r in _rows(
                conn,
                f"SELECT service_type, max_chargeable_kg, max_ldm, priority "
                f"FROM ref.service_type_rule WHERE {valid} ORDER BY priority",
                (reference_date, reference_date),
            )
        ]
        hist = _rows(
            conn,
            f"SELECT rule_id, lookback_months, min_shipments, low_percentile, high_percentile "
            f"FROM ref.history_rule WHERE {valid}",
            (reference_date, reference_date),
        )[0]
        history = {
            "rule_id": hist[0],
            "lookback_months": hist[1],
            "min_shipments": hist[2],
            "low": hist[3],
            "high": hist[4],
        }
        history_bands: dict[str, list] = {}
        for stype, code, measure, low, high in _rows(
            conn,
            "SELECT service_type, band_code, measure, from_value, to_value "
            "FROM ref.history_weight_band WHERE rule_id = %s ORDER BY service_type, from_value",
            (history["rule_id"],),
        ):
            history_bands.setdefault(stype, []).append((code, measure, low, high))
        packaging = {
            r[0]: Packaging(r[0], r[1], r[2], r[3], r[4], r[5], r[6])
            for r in _rows(
                conn,
                "SELECT code, length_cm, width_cm, max_height_cm, tare_kg, default_stackable, "
                "counts_as_pallet FROM ref.packaging_type ORDER BY code",
            )
        }
        organisation_names = {
            r[0]
            for r in _rows(
                conn,
                "SELECT DISTINCT place FROM silver.postal_code_place WHERE accuracy IS NULL "
                "EXCEPT SELECT place FROM silver.postal_code_place WHERE accuracy IS NOT NULL",
            )
        }
        file_hash = _rows(
            conn,
            "SELECT l.file_hash FROM ref.postal_code_source AS s "
            "JOIN ops.load_log AS l USING (load_id)",
        )[0][0]

    with ZONE_MAP_SEED.open(encoding="utf-8") as f:
        zone_map_rows = list(csv.DictReader(f))
    with COMPANY_FILE.open(encoding="utf-8") as f:
        company = yaml.safe_load(f)

    return Reference(
        postcodes=postcodes,
        known_plz=known,
        zone_map=zone_map,
        zone_map_rows=zone_map_rows,
        zone_bands=bands,
        catchment=catchment,
        rules=rules,
        service_rules=service_rules,
        history=history,
        history_bands=history_bands,
        packaging=packaging,
        organisation_names=organisation_names,
        company=company,
        postcode_file_hash=file_hash,
    )


class MemoryGeoRepository:
    """GeoRepository (pricing_engine.geo) on the reference data in memory.

    Rules are those valid on the reference date, valid for the whole history (see module
    docstring); distances are not cached.
    """

    def __init__(self, ref: Reference):
        self.ref = ref

    def postcode(self, plz: str) -> dict | None:
        p = self.ref.postcodes.get(plz)
        if p is None:
            return None
        return {
            "primary_city": p.city,
            "state": p.state,
            "lat": p.lat,
            "lon": p.lon,
            "plz2": p.plz2,
            "is_island": p.is_island,
            "island_surcharge": p.island_surcharge,
            "location_accuracy": "EXACT",
            "review_required": False,
            "review_reason": None,
        }

    def area(self, level: str, area: str) -> dict | None:
        return None

    def nearest_postcodes(self, plz: str, limit: int) -> list[str]:
        return []

    def rule_value(self, code: str, on_date: date) -> Decimal:
        return self.ref.rules[code]

    def zone_bands(self, tariff_id: str, on_date: date) -> list[ZoneBand]:
        return self.ref.zone_bands

    def catchment_plz2(self) -> set[str]:
        return set(self.ref.catchment)

    def zone_map_zone(self, tariff_id: str, plz2: str) -> int | None:
        return self.ref.zone_map.get(plz2)

    def current_postcode_load(self):
        return "memory"

    def cached_straight_km(self, from_plz: str, to_plz: str, load_id) -> Decimal | None:
        return None

    def store_distance(self, from_plz, to_plz, straight_km, road_km, load_id) -> None:
        return None


def relative(path: Path) -> str:
    return path.relative_to(PROJECT_ROOT).as_posix()
