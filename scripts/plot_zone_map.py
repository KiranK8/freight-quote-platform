"""Draw the zone map: every postcode as a dot coloured by its tariff zone, the depot
marked, islands circled. Saves docs/images/zone_map.png.

Usage (from the project root, venv active):
    python scripts/plot_zone_map.py
"""

import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw into a file, no window
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # make "common" importable

from common.db import connect  # noqa: E402

OUTPUT = PROJECT_ROOT / "docs" / "images" / "zone_map.png"
TARIFF_ID = "STANDARD"
DEPOT_ID = "HAM"

POSTCODES_SQL = """
    SELECT p.lon, p.lat, m.zone, p.is_island
    FROM ref.postal_code AS p
    JOIN ref.tariff_zone_map AS m
      ON m.tariff_id = %s AND p.plz2 BETWEEN m.plz2_from AND m.plz2_to
"""
DEPOT_SQL = """
    SELECT p.lon, p.lat, d.name, d.plz FROM ref.depot AS d
    JOIN ref.postal_code AS p ON p.plz = d.plz WHERE d.depot_id = %s
"""


def main() -> int:
    with connect(autocommit=True) as conn:
        points = conn.execute(POSTCODES_SQL, (TARIFF_ID,)).fetchall()
        depot = conn.execute(DEPOT_SQL, (DEPOT_ID,)).fetchone()
    lon = [float(p[0]) for p in points]
    lat = [float(p[1]) for p in points]
    zone = [p[2] for p in points]
    zones = sorted(set(zone))

    colours = ListedColormap(plt.get_cmap("viridis", len(zones))(range(len(zones))))
    norm = BoundaryNorm([z - 0.5 for z in zones] + [zones[-1] + 0.5], colours.N)

    fig, ax = plt.subplots(figsize=(8, 10))
    dots = ax.scatter(lon, lat, c=zone, cmap=colours, norm=norm, s=4, linewidths=0)
    islands = [(float(p[0]), float(p[1])) for p in points if p[3]]
    ax.scatter(
        [i[0] for i in islands],
        [i[1] for i in islands],
        s=40,
        facecolors="none",
        edgecolors="black",
        linewidths=0.8,
        label="island postcode",
    )
    ax.scatter(
        [float(depot[0])],
        [float(depot[1])],
        marker="*",
        s=350,
        color="red",
        edgecolors="black",
        label=f"{depot[2]} ({depot[3]})",
        zorder=5,
    )
    # Degrees of longitude are shorter than degrees of latitude in Germany.
    ax.set_aspect(1 / math.cos(math.radians(51)))
    ax.set_xlabel("longitude")
    ax.set_ylabel("latitude")
    ax.set_title(f"Tariff zones ({TARIFF_ID}) from depot {DEPOT_ID}: {len(points):,} postcodes")
    bar = fig.colorbar(dots, ax=ax, ticks=zones, shrink=0.6)
    bar.set_label("zone")
    ax.legend(loc="lower left", fontsize=8)
    fig.text(
        0.01,
        0.005,
        "Postcode data © GeoNames (www.geonames.org), CC BY 4.0",
        fontsize=7,
        color="grey",
    )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT, dpi=150, bbox_inches="tight")
    print(f"Saved {OUTPUT.relative_to(PROJECT_ROOT).as_posix()} ({len(points):,} postcodes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
