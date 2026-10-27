"""Load the GeoNames postcode file for Germany into bronze.raw_postal_code.

Kept for the phase 4 command; the work is done by the load framework (source "geonames"
in config/sources.yaml, reader geonames_zip), so GeoNames is loaded exactly like every
other source: logical file "geonames:DE", duplicate files skipped, one transaction.

Source: https://download.geonames.org/export/zip/DE.zip (CC BY 4.0, see
docs/sources/geonames.md).

Usage (from the project root, venv active):
    python -m ingestion.loaders.geonames                       every download not yet loaded
    python -m ingestion.loaders.geonames data/raw/geonames/2026-10-26/DE.zip
"""

import sys

from ingestion.cli import main as cli_main


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    files = [a for a in args if not a.startswith("-")]
    return cli_main(["load", "--source", "geonames", *[x for f in files for x in ("--file", f)]])


if __name__ == "__main__":
    sys.exit(main())
