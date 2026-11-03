"""Download the GeoNames postcode file (DAG postcode_refresh, started by hand).

Saves https://download.geonames.org/export/zip/DE.zip as data/raw/geonames/<date>/DE.zip,
the folder the GeoNames loader reads (python -m ingestion.loaders.geonames). An unchanged
file is skipped by the loader (same hash), so a refresh without changes changes nothing.

Usage:  python -m jobs.geonames_download [--url URL]
"""

from __future__ import annotations

import argparse
import shutil
import urllib.request
from pathlib import Path

from common.config import PROJECT_ROOT
from jobs.common import today

URL = "https://download.geonames.org/export/zip/DE.zip"


def download(url: str = URL) -> Path:
    folder = PROJECT_ROOT / "data" / "raw" / "geonames" / today().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "DE.zip"
    partial = target.with_suffix(".zip.part")
    with urllib.request.urlopen(url, timeout=120) as answer, partial.open("wb") as out:
        shutil.copyfileobj(answer, out)
    partial.replace(target)  # never a half file under the real name
    print(f"downloaded {target} ({target.stat().st_size / 1024:.0f} KB)")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=URL)
    download(parser.parse_args(argv).url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
