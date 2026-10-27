"""Source catalogue: config/sources.yaml and config/layouts/*.yaml, validated with Pydantic.

The catalogue describes every source once (folder, file name pattern, logical identity,
reader, encoding, number locale, target table, column mapping). The loader reads files
only through it, so a new source needs configuration, not new code.
"""

from __future__ import annotations

import re
import string
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from common.config import CONFIG_DIR

SOURCES_FILE = CONFIG_DIR / "sources.yaml"
LAYOUT_DIR = CONFIG_DIR / "layouts"

# Level 1 bronze tables and the source columns they have (metadata columns excluded).
TARGET_COLUMNS: dict[str, set[str]] = {
    "raw_customer": {
        "customer_no",
        "name",
        "street",
        "plz",
        "city",
        "contact",
        "email",
        "phone",
        "payment_terms",
        "customer_group",
        "credit_limit",
        "status",
    },
    "raw_shipment_history": {
        "shipment_no",
        "ship_date",
        "customer",
        "from_plz",
        "to_plz",
        "service",
        "kg",
        "ldm",
        "pallets",
        "base_freight",
        "diesel",
        "toll",
        "extras",
        "net_total",
        "cost",
        "service_level",
        "packaging",
        "volume",
        "chargeable_kg",
        "zone",
        "discount",
        "insurance",
    },
    "raw_invoice": {
        "invoice_no",
        "invoice_date",
        "customer_no",
        "shipment_no",
        "net",
        "vat",
        "gross",
    },
    "raw_diesel_index": {"period", "price", "unit", "source_url"},
    "raw_diesel_floater_band": {"price_from", "price_to", "surcharge_pct"},
    "raw_excel_cell": set(),
    "raw_document_block": set(),
    "raw_postal_code": set(),
}
READER_TARGETS = {
    "csv": None,  # any row table
    "fixed_width": None,
    "xlsx_cells": "raw_excel_cell",
    "document": "raw_document_block",
    "geonames_zip": "raw_postal_code",
}
ROW_READERS = {"csv", "fixed_width"}


class CatalogueError(Exception):
    """Raised when the catalogue or a layout file is invalid."""


class LayoutColumn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    start: int = Field(ge=1)
    width: int = Field(ge=1)


class Layout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    header_lines: int = Field(ge=0)
    columns: list[LayoutColumn]

    @model_validator(mode="after")
    def _no_overlap(self) -> Layout:
        ordered = sorted(self.columns, key=lambda c: c.start)
        for a, b in zip(ordered, ordered[1:], strict=False):
            if a.start + a.width > b.start:
                raise ValueError(f"columns {a.name} and {b.name} overlap")
        names = [c.name for c in self.columns]
        if len(names) != len(set(names)):
            raise ValueError("column names must be unique")
        return self


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = ""
    source_type: Literal[
        "CUSTOMER",
        "CONTRACT",
        "TARIFF",
        "RATE",
        "SURCHARGE",
        "DIESEL_INDEX",
        "DIESEL_FLOATER",
        "TOLL_RATE",
        "COST_RATE",
        "SHIPMENT_HISTORY",
        "INVOICE",
        "POSTAL_CODE",
    ]
    folder: str
    pattern: str
    recursive: bool = False
    logical_key: str
    reader: Literal["csv", "fixed_width", "xlsx_cells", "document", "geonames_zip"]
    encoding: str | None = None
    delimiter: str | None = None
    layout: str | None = None
    number_locale: Literal["de", "iso"]
    target: str
    columns: dict[str, str] = {}
    layout_spec: Layout | None = None  # filled from config/layouts/<layout>.yaml

    @field_validator("pattern")
    @classmethod
    def _valid_regex(cls, value: str) -> str:
        try:
            re.compile(value)
        except re.error as exc:
            raise ValueError(f"invalid regular expression: {exc}") from exc
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Source:
        if self.target not in TARGET_COLUMNS:
            raise ValueError(f"unknown target table bronze.{self.target}")
        fixed = READER_TARGETS[self.reader]
        if fixed and self.target != fixed:
            raise ValueError(f"reader {self.reader} writes to {fixed}, not {self.target}")
        if self.reader in ROW_READERS:
            if not self.columns or not self.encoding:
                raise ValueError(f"reader {self.reader} needs columns and encoding")
            unknown = set(self.columns.values()) - TARGET_COLUMNS[self.target]
            if unknown:
                raise ValueError(f"columns not in bronze.{self.target}: {sorted(unknown)}")
        if self.reader == "csv" and not self.delimiter:
            raise ValueError("reader csv needs a delimiter")
        if self.reader == "fixed_width" and not self.layout:
            raise ValueError("reader fixed_width needs a layout")
        groups = set(re.compile(self.pattern).groupindex)
        fields = {f for _, f, _, _ in string.Formatter().parse(self.logical_key) if f}
        if fields - groups:
            raise ValueError(f"logical_key uses {sorted(fields - groups)} not named in pattern")
        return self

    def match(self, file_name: str) -> re.Match | None:
        return re.match(rf"(?:{self.pattern})\Z", file_name)

    def key_for(self, file_name: str) -> str:
        m = self.match(file_name)
        if m is None:
            raise CatalogueError(f"{file_name} does not match source {self.name}")
        return self.logical_key.format(**m.groupdict())


class Catalogue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sources: dict[str, Source]

    @model_validator(mode="after")
    def _names(self) -> Catalogue:
        for name, source in self.sources.items():
            source.name = name
        return self

    def folders(self) -> list[str]:
        return sorted({s.folder for s in self.sources.values()})

    def for_folder(self, folder: str) -> list[Source]:
        return [s for s in self.sources.values() if s.folder == folder]


def load_catalogue(path: Path = SOURCES_FILE, layout_dir: Path = LAYOUT_DIR) -> Catalogue:
    """Read and validate the catalogue and its layouts; raises CatalogueError with the reason."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        catalogue = Catalogue.model_validate(data)
        for source in catalogue.sources.values():
            if source.layout:
                layout_file = layout_dir / f"{source.layout}.yaml"
                layout = Layout.model_validate(
                    yaml.safe_load(layout_file.read_text(encoding="utf-8"))
                )
                missing = set(source.columns) - {c.name for c in layout.columns}
                if missing:
                    raise CatalogueError(
                        f"source {source.name}: columns {sorted(missing)} "
                        f"not in layout {source.layout}"
                    )
                source.layout_spec = layout
    except (OSError, yaml.YAMLError, ValueError) as exc:
        raise CatalogueError(f"{path.name}: {exc}") from exc
    return catalogue
