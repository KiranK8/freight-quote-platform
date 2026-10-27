"""Shared helpers of the synthetic data generator.

- configuration and derived random sources (one per source, all from the main seed),
- Decimal money helpers (ROUND_HALF_UP to cents),
- German number and date formatting as found in German business files,
- file writers with fixed encodings and line endings,
- fixed file metadata so that xlsx/docx/pdf files are byte-identical on every run,
- the name guard: generated names must not contain forbidden words or organisation
  names known from the postcode data.
"""

from __future__ import annotations

import csv
import hashlib
import io
import random
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import numpy as np
import yaml

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent
CONFIG_FILE = PACKAGE_DIR / "config.yaml"
FORBIDDEN_WORDS_FILE = PROJECT_ROOT / ".git" / "hooks" / "forbidden-words.txt"

CENT = Decimal("0.01")


# --- configuration and randomness -----------------------------------------------------


def load_config(path: Path = CONFIG_FILE) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def derived_seed(seed: int, name: str) -> int:
    """A seed of its own for every source, derived from the main seed and a name."""
    return int(hashlib.sha256(f"{seed}:{name}".encode()).hexdigest()[:16], 16)


def py_rng(seed: int, name: str) -> random.Random:
    return random.Random(derived_seed(seed, name))


def np_rng(seed: int, name: str) -> np.random.Generator:
    return np.random.Generator(np.random.PCG64(derived_seed(seed, name)))


def pick_weighted(rng: random.Random, weights: dict[str, float]) -> str:
    """Choose a key by weight; keys are sorted so the result never depends on dict order."""
    keys = sorted(weights)
    return rng.choices(keys, weights=[weights[k] for k in keys], k=1)[0]


# --- money and numbers -------------------------------------------------------------------


def D(value: Any) -> Decimal:  # noqa: N802 - short name used everywhere
    """Exact Decimal from text, int, Decimal or a float rounded to 6 places first."""
    if isinstance(value, float):
        return Decimal(f"{value:.6f}")
    return Decimal(str(value))


def money(value: Any) -> Decimal:
    """Round half-up to cents."""
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def round_to(value: Any, places: int) -> Decimal:
    return D(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def de_number(value: Decimal | int, decimals: int = 2, thousands: bool = True) -> str:
    """German number: 1.234,50 (thousands separator optional)."""
    rounded = round_to(value, decimals)
    text = f"{rounded:,.{decimals}f}" if thousands else f"{rounded:.{decimals}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def de_date(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def price_versions(cfg: dict[str, Any]) -> list[tuple[str, date, date]]:
    """(label, valid_from, valid_to) of the dated price files, oldest first."""
    versions = cfg["price_versions"]
    return sorted(
        ((label, v["valid_from"], v["valid_to"]) for label, v in versions.items()),
        key=lambda v: v[1],
    )


def version_year(valid_to: date) -> int:
    """Year a version belongs to: the year of its last valid day."""
    return (valid_to - timedelta(days=1)).year


def validity_text(valid_from: date, valid_to: date) -> str:
    """German validity as printed on price files; valid_to is the first day no longer valid."""
    return f"gültig vom {de_date(valid_from)} bis {de_date(valid_to - timedelta(days=1))}"


def excel_serial(d: date) -> int:
    """Excel date number (days since 1899-12-30)."""
    return (d - date(1899, 12, 30)).days


# --- planted issues and outputs -------------------------------------------------------------


@dataclass(frozen=True)
class Planted:
    """One deliberate problem in a generated file, with the correct value."""

    file: str
    location: str
    issue_type: str
    original_value: str
    correct_value: str
    expected_handling: str


@dataclass
class Output:
    """Generated files (relative path -> bytes) and the issues planted in them."""

    files: dict[str, bytes] = field(default_factory=dict)
    planted: list[Planted] = field(default_factory=list)

    def add(self, path: str, data: bytes) -> None:
        if path in self.files:
            raise ValueError(f"file generated twice: {path}")
        self.files[path] = data

    def extend(self, other: Output) -> None:
        for path, data in other.files.items():
            self.add(path, data)
        self.planted.extend(other.planted)


# --- text file writers -------------------------------------------------------------------


def csv_bytes(
    header: list[str],
    rows: list[list[Any]],
    sep: str = ";",
    encoding: str = "utf-8",
    newline: str = "\r\n",
) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=sep, lineterminator=newline, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(header)
    for row in rows:
        writer.writerow(["" if v is None else v for v in row])
    return buffer.getvalue().encode(encoding)


def fixed_width_bytes(
    columns: list[tuple[str, int, str]],
    rows: list[list[Any]],
    encoding: str = "cp1252",
    newline: str = "\r\n",
) -> bytes:
    """Fixed-width text: columns are (name, width, 'L' or 'R') separated by one space;
    a value longer than its column is an error (never cut silently)."""

    def cell(value: Any, width: int, align: str) -> str:
        text = "" if value is None else str(value)
        if len(text) > width:
            raise ValueError(f"value {text!r} longer than column width {width}")
        return text.rjust(width) if align == "R" else text.ljust(width)

    lines = [" ".join(cell(name, w, "L") for name, w, _ in columns).rstrip()]
    for row in rows:
        cells = (cell(v, w, a) for v, (_, w, a) in zip(row, columns, strict=True))
        lines.append(" ".join(cells).rstrip())
    return (newline.join(lines) + newline).encode(encoding)


# --- fixed metadata for office files ----------------------------------------------------------


def fixed_datetime(config: dict[str, Any]) -> datetime:
    d = config["reference_date"]
    return datetime(d.year, d.month, d.day, 0, 0, 0)


_CORE_DATES = re.compile(
    rb"(<dcterms:(created|modified)[^>]*>)[^<]*(</dcterms:(created|modified)>)"
)


def normalize_zip(data: bytes, stamp: datetime) -> bytes:
    """Rewrite an xlsx/docx archive so it is byte-identical on every run and machine.

    Every entry gets the same timestamp and system marker, entries keep their order,
    and the created/modified dates inside docProps/core.xml are set to the stamp.
    """
    iso = stamp.strftime("%Y-%m-%dT%H:%M:%SZ").encode()
    source = zipfile.ZipFile(io.BytesIO(data))
    target_buffer = io.BytesIO()
    with zipfile.ZipFile(target_buffer, "w") as target:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename == "docProps/core.xml":
                content = _CORE_DATES.sub(lambda m: m.group(1) + iso + m.group(3), content)
            fixed = zipfile.ZipInfo(info.filename, date_time=stamp.timetuple()[:6])
            fixed.compress_type = zipfile.ZIP_DEFLATED
            fixed.create_system = 0
            fixed.external_attr = 0
            target.writestr(fixed, content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    return target_buffer.getvalue()


def xlsx_bytes(workbook, stamp: datetime, author: str) -> bytes:
    """Save an openpyxl workbook with fixed metadata."""
    props = workbook.properties
    props.creator = author
    props.lastModifiedBy = author
    props.created = stamp
    props.modified = stamp
    buffer = io.BytesIO()
    workbook.save(buffer)
    return normalize_zip(buffer.getvalue(), stamp)


def docx_bytes(document, stamp: datetime, author: str, title: str) -> bytes:
    """Save a python-docx document with fixed metadata."""
    props = document.core_properties
    props.author = author
    props.last_modified_by = author
    props.title = title
    props.created = stamp
    props.modified = stamp
    props.revision = 1
    buffer = io.BytesIO()
    document.save(buffer)
    return normalize_zip(buffer.getvalue(), stamp)


def pdf_bytes(flowables: list, author: str, title: str) -> bytes:
    """Build a text-based A4 PDF with reportlab in invariant mode (fixed date and file id)."""
    from reportlab import rl_config
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate

    rl_config.invariant = 1
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=title,
        author=author,
        creator=author,
        subject=title,
        leftMargin=2.2 * cm,
        rightMargin=2.2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    doc.build(flowables)
    return buffer.getvalue()


# --- name guard -------------------------------------------------------------------------------


def load_forbidden_patterns(path: Path = FORBIDDEN_WORDS_FILE) -> list[re.Pattern]:
    """Patterns from the local word list of the Git hooks (empty if the hooks are missing)."""
    if not path.is_file():
        return []
    patterns = []
    for line in path.read_text(encoding="utf-8").splitlines():
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith("w:"):
            patterns.append(re.compile(rf"(?<![a-z0-9_]){re.escape(entry[2:])}(?![a-z0-9_])", re.I))
        else:
            patterns.append(re.compile(re.escape(entry), re.I))
    return patterns


class NameGuard:
    """Rejects names containing a forbidden word or a known organisation name."""

    def __init__(self, forbidden: list[re.Pattern], organisation_names: set[str]):
        self.forbidden = forbidden
        # Only distinctive organisation names (6+ characters) are checked as whole words.
        self.organisations = sorted(n for n in organisation_names if len(n) >= 6)
        self._lower = [n.lower() for n in self.organisations]

    def problem(self, name: str) -> str | None:
        for pattern in self.forbidden:
            if pattern.search(name):
                return "forbidden word"
        low = name.lower()
        for org in self._lower:
            if org in low and re.search(rf"(?<!\w){re.escape(org)}(?!\w)", low):
                return f"organisation name '{org}'"
        return None

    def check(self, name: str) -> bool:
        return self.problem(name) is None


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
