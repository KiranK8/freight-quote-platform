"""Plausibility report: our road km (haversine x detour factor) against approximate real
road distances of well-known routes. A report, not a pass/fail test; nothing is stored.

Usage (from the project root, venv active):
    python scripts/geo_plausibility_report.py
"""

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # make "pricing_engine" importable

from pricing_engine.geo import (  # noqa: E402
    DbGeoRepository,
    connect_api,
    haversine_km,
    lookup_plz,
    road_km,
)

# (from, to, label, approximate real road km between the city centres)
ROUTES = [
    ("20095", "80331", "Hamburg - München", 775),
    ("20095", "10117", "Hamburg - Berlin", 290),
    ("10117", "80331", "Berlin - München", 585),
    ("50667", "80331", "Köln - München", 575),
    ("20095", "50667", "Hamburg - Köln", 425),
    ("60311", "01067", "Frankfurt - Dresden", 460),
]


def main() -> int:
    today = date.today()
    with connect_api() as conn:
        repo = DbGeoRepository(conn)
        factor = repo.rule_value("DETOUR_FACTOR", today)
        minimum = repo.rule_value("MIN_DISTANCE_KM", today)
        print(f"Detour factor {factor}, minimum {minimum} km (rules valid {today})\n")
        print(
            f"{'Route':<22}{'straight':>9}{'ours':>7}{'real':>7}{'ours/real':>11}{'real/straight':>15}"
        )
        for start, end, label, real in ROUTES:
            a, b = lookup_plz(repo, start), lookup_plz(repo, end)
            straight = haversine_km(float(a.lat), float(a.lon), float(b.lat), float(b.lon))
            ours = road_km(straight, factor, minimum)
            ratio = Decimal(ours) / Decimal(real)
            needed = Decimal(real) / straight
            print(f"{label:<22}{straight:>9.0f}{ours:>7}{real:>7}{ratio:>11.2f}{needed:>15.2f}")
    print("\nours/real above 1: we charge more km than driven; below 1: fewer.")
    print("real/straight: the detour factor that would match this route exactly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
