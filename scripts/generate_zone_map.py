"""Generate the zone map seed dbt_project/seeds/tariff_zone_map.csv.

For every postcode area (first two digits): road km from the depot to the area
centroid = haversine x DETOUR_FACTOR (rounded, at least MIN_DISTANCE_KM), zone from
ref.zone_band. All values come from the database rules valid today.

The zone map is a fixed appendix of the price list: run this only when the business
agrees to a new map, review the differences (git diff), then load it with
.\\scripts\\dbt.ps1 seed --select tariff_zone_map.

Usage (from the project root, venv active):
    python scripts/generate_zone_map.py            write the CSV and print the map
    python scripts/generate_zone_map.py --check    print only, do not write
"""

import argparse
import csv
import sys
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # make "common" and "pricing_engine" importable

from common.config import ConfigError  # noqa: E402
from common.db import DatabaseUnavailable, connect  # noqa: E402
from pricing_engine.geo import ZoneBand, haversine_km, road_km, zone_for_km  # noqa: E402

SEED_FILE = PROJECT_ROOT / "dbt_project" / "seeds" / "tariff_zone_map.csv"
TARIFF_ID = "STANDARD"
DEPOT_ID = "HAM"

RULE_SQL = """
    SELECT value FROM ref.conversion_rule
    WHERE rule_code = %s AND valid_from <= current_date
      AND (valid_to IS NULL OR current_date < valid_to)
"""
BANDS_SQL = """
    SELECT zone, km_from, km_to FROM ref.zone_band
    WHERE tariff_id = %s AND valid_from <= current_date
      AND (valid_to IS NULL OR current_date < valid_to)
    ORDER BY zone
"""
DEPOT_SQL = """
    SELECT d.plz, p.lat, p.lon FROM ref.depot AS d
    JOIN ref.postal_code AS p ON p.plz = d.plz
    WHERE d.depot_id = %s
"""
AREAS_SQL = """
    SELECT area, lat, lon, main_city FROM ref.plz_area_centroid
    WHERE level = 'PLZ2' ORDER BY area
"""


def calculate(conn) -> list[dict]:
    def rule(code: str) -> Decimal:
        row = conn.execute(RULE_SQL, (code,)).fetchone()
        if row is None:
            raise ConfigError(f"no value of {code} valid today in ref.conversion_rule")
        return row[0]

    factor, minimum = rule("DETOUR_FACTOR"), rule("MIN_DISTANCE_KM")
    bands = [ZoneBand(*r) for r in conn.execute(BANDS_SQL, (TARIFF_ID,)).fetchall()]
    if not bands:
        raise ConfigError(f"no zone bands of tariff {TARIFF_ID} valid today")
    depot = conn.execute(DEPOT_SQL, (DEPOT_ID,)).fetchone()
    if depot is None:
        raise ConfigError(f"depot {DEPOT_ID} or its postcode not found")
    _, depot_lat, depot_lon = depot

    rows = []
    for area, lat, lon, main_city in conn.execute(AREAS_SQL).fetchall():
        straight = haversine_km(float(depot_lat), float(depot_lon), float(lat), float(lon))
        km = road_km(straight, factor, minimum)
        rows.append(
            {
                "tariff_id": TARIFF_ID,
                "plz2_from": area,
                "plz2_to": area,
                "zone": zone_for_km(km, bands),
                "km_from_depot": km,
                "main_city": main_city,
            }
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the tariff zone map seed.")
    parser.add_argument("--check", action="store_true", help="print only, do not write")
    args = parser.parse_args(argv)
    try:
        with connect(autocommit=True) as conn:
            rows = calculate(conn)
    except (ConfigError, DatabaseUnavailable) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    for zone in sorted({r["zone"] for r in rows}):
        areas = [r for r in rows if r["zone"] == zone]
        listed = ", ".join(
            f"{r['plz2_from']} {r['main_city']} ({r['km_from_depot']})" for r in areas
        )
        print(f"Zone {zone} ({len(areas)} areas): {listed}")
    if args.check:
        print("\nCheck only: nothing written.")
        return 0
    with SEED_FILE.open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nWritten: {SEED_FILE.relative_to(PROJECT_ROOT).as_posix()} ({len(rows)} areas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
