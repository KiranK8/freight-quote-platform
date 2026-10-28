"""Validation of the business rule configuration files.

Checks config/business_rules.yaml, config/company.yaml and config/quote_terms.yaml
before anything is written to the database:
- types (numbers are numbers, dates are dates, codes are known),
- plausibility ranges (to catch typos, not to define business values),
- rules across values: validity periods per code follow each other without gap or
  overlap, service type limits increase, size bands are gap-free, every quote term
  exists in German and English.

All problems of all files are collected and reported together, each naming the file,
the key and what is wrong.

Usage:
    from common.rules_schema import load_rules_config, RulesValidationError
    config = load_rules_config()      # raises RulesValidationError with .errors
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    ValidationError,
    model_validator,
)

from common.config import CONFIG_DIR

BUSINESS_RULES_FILE = "business_rules.yaml"
COMPANY_FILE = "company.yaml"
QUOTE_TERMS_FILE = "quote_terms.yaml"

SERVICE_TYPES = ("GROUPAGE", "PART_LOAD", "FTL")  # in increasing size

# Plausibility ranges (inclusive) for conversion factors: they catch typos such as
# 2500 instead of 250. They are not business values; those live in the YAML file.
CONVERSION_RANGES: dict[str, tuple[Decimal, Decimal]] = {
    "CBM_TO_KG": (Decimal("100"), Decimal("500")),
    "LDM_TO_KG": (Decimal("1000"), Decimal("2500")),
    "LDM_DIVISOR": (Decimal("2"), Decimal("3")),
    "TRUCK_LDM": (Decimal("10"), Decimal("16")),
    "TRUCK_MAX_KG": (Decimal("10000"), Decimal("40000")),
    "GROUPAGE_ROUND_KG": (Decimal("1"), Decimal("1000")),
    "STACKABLE_LDM_FACTOR": (Decimal("0.1"), Decimal("1")),
    "DETOUR_FACTOR": (Decimal("1"), Decimal("2")),
    "MIN_DISTANCE_KM": (Decimal("1"), Decimal("50")),
    # phase 7 (pricing engine)
    "BREAK_WEIGHT_ENABLED": (Decimal("0"), Decimal("1")),
    "VEHICLE_7_5T_MAX_KG": (Decimal("1000"), Decimal("5000")),
    "VEHICLE_7_5T_MAX_LDM": (Decimal("3"), Decimal("8")),
    "VEHICLE_12T_MAX_KG": (Decimal("3000"), Decimal("8000")),
    "VEHICLE_12T_MAX_LDM": (Decimal("5"), Decimal("10")),
    "TOLL_KM_SHARE": (Decimal("0.5"), Decimal("1")),
    "TOLL_CO2_CLASS": (Decimal("1"), Decimal("5")),
    "REVIEW_ZONE_EDGE_KM": (Decimal("0"), Decimal("50")),
    "PART_LOAD_COST_FACTOR": (Decimal("1"), Decimal("2")),
    "MAX_LENGTH_CM": (Decimal("100"), Decimal("1400")),
    "MAX_WIDTH_CM": (Decimal("50"), Decimal("260")),
    "MAX_HEIGHT_CM": (Decimal("50"), Decimal("300")),
    "MAX_UNIT_WEIGHT_KG": (Decimal("100"), Decimal("24000")),
    # phase 8 (request contract)
    "PICKUP_LEAD_WORKING_DAYS": (Decimal("0"), Decimal("10")),
    "PICKUP_MAX_DAYS_AHEAD": (Decimal("7"), Decimal("365")),
}

# Rules that are switches or class numbers: only whole numbers are allowed.
WHOLE_NUMBER_RULES = (
    "BREAK_WEIGHT_ENABLED",
    "TOLL_CO2_CLASS",
    "PICKUP_LEAD_WORKING_DAYS",
    "PICKUP_MAX_DAYS_AHEAD",
)


class RulesValidationError(Exception):
    """Raised when one or more configuration files are invalid; .errors lists them."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("Invalid configuration:\n" + "\n".join(f"  - {e}" for e in errors))


# --- reusable value types --------------------------------------------------------


def _number(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal):
        raise ValueError(
            f"must be a number written with a dot as decimal separator, without quotes "
            f"(got {value!r})"
        )
    return Decimal(str(value))


def _date(value: Any) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    raise ValueError(f"must be a date written as YYYY-MM-DD without quotes (got {value!r})")


def _plz(value: Any) -> str:
    if isinstance(value, int):
        raise ValueError(
            f'must be written in quotes, e.g. "01067" (without quotes YAML reads {value!r} '
            "as a number and loses leading zeros)"
        )
    if not isinstance(value, str) or not re.match(r"[0-9]{5}\Z", value):
        raise ValueError(f"must be a German postcode with exactly 5 digits (got {value!r})")
    return value


def _pattern(regex: str, what: str):
    def check(value: Any) -> Any:
        # match + \Z = the whole text must match the pattern
        if value is not None and (
            not isinstance(value, str) or not re.match(rf"(?:{regex})\Z", value)
        ):
            raise ValueError(f"must be {what} (got {value!r})")
        return value

    return check


Number = Annotated[Decimal, BeforeValidator(_number)]
YamlDate = Annotated[date, BeforeValidator(_date)]
Plz = Annotated[str, BeforeValidator(_plz)]
Code = Annotated[str, BeforeValidator(_pattern(r"[A-Z][A-Z0-9_]*", "an upper-case code"))]
Text = Annotated[str, Field(min_length=1)]
Status = Literal["ASSUMPTION", "CONFIRMED"]
ServiceType = Literal["GROUPAGE", "PART_LOAD", "FTL"]


class _Model(BaseModel):
    # Unknown keys are errors, so a misspelt key is not silently ignored.
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


def _in_range(value: Decimal, low: Decimal, high: Decimal, path: str, unit: str = "") -> None:
    if not low <= value <= high:
        raise ValueError(
            f"{path}: {value} is outside the allowed range {low}-{high} {unit}".rstrip()
        )


# --- validity periods --------------------------------------------------------------


class Version(_Model):
    """Common part of every versioned value: half-open period [valid_from, valid_to)."""

    valid_from: YamlDate
    valid_to: YamlDate | None  # required key: write null for open-ended
    status: Status
    source_note: Text

    @model_validator(mode="after")
    def _period(self) -> Version:
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            raise ValueError(
                f"valid_to {self.valid_to} must be after valid_from {self.valid_from} "
                "(valid_to is the first day the value no longer applies)"
            )
        return self


def check_periods(versions: list[Version], path: str) -> None:
    """Versions of one code must follow each other without gap or overlap."""
    ordered = sorted(versions, key=lambda v: v.valid_from)
    for earlier, later in zip(ordered, ordered[1:], strict=False):
        start, nxt = earlier.valid_from, later.valid_from
        if start == nxt:
            raise ValueError(f"{path}: two versions start on {start}")
        if earlier.valid_to is None:
            raise ValueError(
                f"{path}: the version from {start} is open-ended (valid_to: null) but a later "
                f"version starts on {nxt}; set valid_to: {nxt} on the earlier version"
            )
        if earlier.valid_to > nxt:
            raise ValueError(
                f"{path}: the version from {start} runs until {earlier.valid_to} but the next "
                f"one already starts on {nxt} (overlap); valid_to must equal {nxt}"
            )
        if earlier.valid_to < nxt:
            raise ValueError(
                f"{path}: no value between {earlier.valid_to} and {nxt} (gap); set valid_to "
                f"of the version from {start} to {nxt}"
            )


def version_on(versions: list[Version], day: date) -> Version | None:
    """The version valid on a day: valid_from <= day < valid_to."""
    for v in versions:
        if v.valid_from <= day and (v.valid_to is None or day < v.valid_to):
            return v
    return None


# --- business_rules.yaml ---------------------------------------------------------


class ConversionVersion(Version):
    value: Number


class ConversionRule(_Model):
    unit: Text
    description: Text
    versions: list[ConversionVersion] = Field(min_length=1)


class ServiceTypeVersion(Version):
    max_chargeable_kg: Number
    max_ldm: Number
    priority: StrictInt = Field(ge=1)


class ServiceTypeRule(_Model):
    versions: list[ServiceTypeVersion] = Field(min_length=1)


class MarginVersion(Version):
    min_margin_pct: Number
    max_auto_quote_eur: Number
    approval_role: Literal["ANALYST", "ADMIN"]


class MarginRule(_Model):
    versions: list[MarginVersion] = Field(min_length=1)


class VatVersion(Version):
    rate: Number


class VatRule(_Model):
    versions: list[VatVersion] = Field(min_length=1)


class _Setting(_Model):
    description: Text
    status: Status
    source_note: Text


class ValidityDaysSetting(_Setting):
    value: StrictInt = Field(ge=1, le=90)


class QuotePrefixSetting(_Setting):
    # Fixed by quote.next_quote_id() and the quote_id check (migration V007).
    value: Literal["Q"]


class CurrencySetting(_Setting):
    value: Literal["EUR"]


class RoundingSetting(_Setting):
    value: Literal["HALF_UP_CENT"]


class BoolSetting(_Setting):
    value: StrictBool


class GuestPriceSetting(_Setting):
    value: Literal["STANDARD_TARIFF_ONLY", "REQUEST_ONLY"]


class QuoteSettings(_Model):
    validity_days: ValidityDaysSetting
    quote_prefix: QuotePrefixSetting
    currency: CurrencySetting
    money_rounding: RoundingSetting
    auto_quote_enabled: BoolSetting
    guest_price_mode: GuestPriceSetting


class Band(_Model):
    code: Code
    from_value: Number = Field(alias="from")
    to_value: Number | None = Field(alias="to")


class BandSet(_Model):
    """Bands cover (from, to]: over from, up to and including to."""

    measure: Literal["KG", "LDM"]
    bands: list[Band] = Field(min_length=1)

    @model_validator(mode="after")
    def _gap_free(self) -> BandSet:
        codes = [b.code for b in self.bands]
        if len(codes) != len(set(codes)):
            raise ValueError("band codes must be unique")
        if self.bands[0].from_value != 0:
            raise ValueError(
                f"the first band must start at 0 (starts at {self.bands[0].from_value})"
            )
        for earlier, later in zip(self.bands, self.bands[1:], strict=False):
            if earlier.to_value is None:
                raise ValueError(f"band {earlier.code} has no upper limit but is not the last band")
            if later.from_value != earlier.to_value:
                kind = "gap" if later.from_value > earlier.to_value else "overlap"
                raise ValueError(
                    f"{kind} between band {earlier.code} (up to {earlier.to_value}) and band "
                    f"{later.code} (from {later.from_value}); 'from' must equal the previous 'to'"
                )
        for band in self.bands:
            if band.to_value is not None and band.to_value <= band.from_value:
                raise ValueError(f"band {band.code}: 'to' must be greater than 'from'")
        return self


class HistoryVersion(Version):
    rule_id: Code
    lookback_months: StrictInt = Field(ge=1, le=60)
    min_shipments: StrictInt = Field(ge=1)
    low_percentile: Number
    high_percentile: Number
    compare_measure: Literal["NET_BASE_PER_100KG", "NET_BASE_PER_LDM", "NET_BASE_PER_KM"]
    weight_bands: dict[ServiceType, BandSet]

    @model_validator(mode="after")
    def _percentiles_and_types(self) -> HistoryVersion:
        if not 0 < self.low_percentile < self.high_percentile < 100:
            raise ValueError(
                f"percentiles must satisfy 0 < low < high < 100 "
                f"(got low {self.low_percentile}, high {self.high_percentile})"
            )
        missing = [t for t in SERVICE_TYPES if t not in self.weight_bands]
        if missing:
            raise ValueError(f"weight_bands missing for: {', '.join(missing)}")
        return self


class HistoryRules(_Model):
    versions: list[HistoryVersion] = Field(min_length=1)


class ZoneBand(_Model):
    """A zone covers road km over km_from up to and including km_to: (km_from, km_to]."""

    zone: StrictInt = Field(ge=1)
    km_from: StrictInt = Field(ge=0)
    km_to: StrictInt | None


class ZoneBandVersion(Version):
    bands: list[ZoneBand] = Field(min_length=1)

    @model_validator(mode="after")
    def _contiguous(self) -> ZoneBandVersion:
        bands = self.bands
        if bands[0].km_from != 0:
            raise ValueError(f"the first zone must start at 0 km (starts at {bands[0].km_from})")
        for i, band in enumerate(bands, start=1):
            if band.zone != i:
                raise ValueError(
                    "zone numbers must be 1, 2, 3, ... in order "
                    f"(position {i} has zone {band.zone})"
                )
            if band.km_to is not None and band.km_to <= band.km_from:
                raise ValueError(f"zone {band.zone}: km_to must be greater than km_from")
        for earlier, later in zip(bands, bands[1:], strict=False):
            if earlier.km_to is None:
                raise ValueError(f"zone {earlier.zone} has no upper limit but is not the last zone")
            if later.km_from != earlier.km_to:
                kind = "gap" if later.km_from > earlier.km_to else "overlap"
                raise ValueError(
                    f"{kind} between zone {earlier.zone} (up to {earlier.km_to} km) and zone "
                    f"{later.zone} (from {later.km_from} km); km_from must equal the previous km_to"
                )
        if bands[-1].km_to is not None:
            raise ValueError(
                f"the last zone ({bands[-1].zone}) must be open-ended (km_to: null), "
                "otherwise long distances have no zone"
            )
        return self


class ZoneBandRule(_Model):
    versions: list[ZoneBandVersion] = Field(min_length=1)


class BusinessRules(_Model):
    conversion_rules: dict[str, ConversionRule]
    service_type_rules: dict[ServiceType, ServiceTypeRule]
    margin_policy: dict[ServiceType, MarginRule]
    vat_rates: dict[Annotated[str, Field(pattern=r"^[A-Z]{2}$")], VatRule]
    quote_settings: QuoteSettings
    history_rules: HistoryRules
    zone_bands: dict[Code, ZoneBandRule]

    @model_validator(mode="after")
    def _cross_checks(self) -> BusinessRules:
        # Conversion factors: known codes, all present, values in range, periods.
        unknown = sorted(set(self.conversion_rules) - set(CONVERSION_RANGES))
        if unknown:
            raise ValueError(
                f"conversion_rules: unknown code(s) {', '.join(unknown)} (check spelling)"
            )
        missing = sorted(set(CONVERSION_RANGES) - set(self.conversion_rules))
        if missing:
            raise ValueError(f"conversion_rules: missing code(s) {', '.join(missing)}")
        for code, rule in self.conversion_rules.items():
            low, high = CONVERSION_RANGES[code]
            for i, v in enumerate(rule.versions):
                _in_range(
                    v.value, low, high, f"conversion_rules.{code}.versions[{i}].value", rule.unit
                )
                if code in WHOLE_NUMBER_RULES and v.value != v.value.to_integral_value():
                    raise ValueError(
                        f"conversion_rules.{code}.versions[{i}].value: {v.value} must be a "
                        "whole number"
                    )
            check_periods(rule.versions, f"conversion_rules.{code}")

        # Margin policy: every service type, sensible range, periods.
        for stype in SERVICE_TYPES:
            if stype not in self.margin_policy:
                raise ValueError(f"margin_policy: missing service type {stype}")
            for i, v in enumerate(self.margin_policy[stype].versions):
                path = f"margin_policy.{stype}.versions[{i}]"
                _in_range(v.min_margin_pct, Decimal(0), Decimal(50), f"{path}.min_margin_pct", "%")
                if v.max_auto_quote_eur <= 0:
                    raise ValueError(f"{path}.max_auto_quote_eur: must be greater than 0")
            check_periods(self.margin_policy[stype].versions, f"margin_policy.{stype}")

        # VAT: Germany required, 0-30 %, periods.
        if "DE" not in self.vat_rates:
            raise ValueError("vat_rates: the rate for DE is missing")
        for country, rule in self.vat_rates.items():
            for i, v in enumerate(rule.versions):
                _in_range(
                    v.rate, Decimal(0), Decimal(30), f"vat_rates.{country}.versions[{i}].rate", "%"
                )
            check_periods(rule.versions, f"vat_rates.{country}")

        # Service types: all present, periods, limits increase GROUPAGE < PART_LOAD < FTL.
        for stype in SERVICE_TYPES:
            if stype not in self.service_type_rules:
                raise ValueError(f"service_type_rules: missing service type {stype}")
            check_periods(self.service_type_rules[stype].versions, f"service_type_rules.{stype}")
        days = sorted({v.valid_from for r in self.service_type_rules.values() for v in r.versions})
        for day in days:
            active = [version_on(self.service_type_rules[t].versions, day) for t in SERVICE_TYPES]
            if any(a is None for a in active):
                continue  # a type without a version on this day is reported by its own check
            for field in ("max_chargeable_kg", "max_ldm", "priority"):
                values = [getattr(a, field) for a in active]
                if not values[0] < values[1] < values[2]:
                    raise ValueError(
                        f"service_type_rules: on {day} {field} must increase "
                        f"GROUPAGE < PART_LOAD < FTL (got {', '.join(str(x) for x in values)})"
                    )

        # History rule: one version at a time, unique ids, bands end at the type limits.
        versions = self.history_rules.versions
        check_periods(versions, "history_rules")
        ids = [v.rule_id for v in versions]
        if len(ids) != len(set(ids)):
            raise ValueError("history_rules: rule_id values must be unique")
        for i, hv in enumerate(versions):
            for stype, band_set in hv.weight_bands.items():
                limit_version = version_on(self.service_type_rules[stype].versions, hv.valid_from)
                last = band_set.bands[-1].to_value
                if limit_version is None or last is None:
                    continue
                limit = (
                    limit_version.max_chargeable_kg
                    if band_set.measure == "KG"
                    else limit_version.max_ldm
                )
                if last != limit:
                    raise ValueError(
                        f"history_rules.versions[{i}].weight_bands.{stype}: the last band ends at "
                        f"{last} but the {stype} limit is {limit} {band_set.measure.lower()}; "
                        "the bands must cover the whole service type"
                    )

        # Zone bands: the standard tariff is required; versions per tariff without gap/overlap.
        if "STANDARD" not in self.zone_bands:
            raise ValueError("zone_bands: the tariff STANDARD is missing")
        for tariff, rule in self.zone_bands.items():
            check_periods(rule.versions, f"zone_bands.{tariff}")
        return self


# --- company.yaml -------------------------------------------------------------------


class Address(_Model):
    street: Text
    postal_code: Plz
    city: Text
    country: Annotated[str, Field(pattern=r"^[A-Z]{2}$")]


class Company(_Model):
    valid_from: YamlDate
    name: Text
    address: Address
    vat_id: Annotated[str, BeforeValidator(_pattern(r"DE[0-9]{9}", "DE followed by 9 digits"))]
    contact_email: Annotated[
        str, BeforeValidator(_pattern(r"[^@\s]+@[^@\s]+\.[^@\s]+", "an e-mail address"))
    ]
    phone: str | None
    website: str | None
    register_court: str | None
    register_no: str | None
    managing_director: str | None
    iban: Annotated[
        str | None,
        BeforeValidator(_pattern(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", "an IBAN without spaces")),
    ]
    bic: Annotated[
        str | None,
        BeforeValidator(
            _pattern(r"[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?", "a BIC (8 or 11 characters)")
        ),
    ]
    bank_name: str | None
    logo_path: Text


# --- quote_terms.yaml ---------------------------------------------------------------


class Term(_Model):
    term_no: StrictInt = Field(ge=1)
    de: Text
    en: Text


class QuoteTerms(_Model):
    status: Status
    source_note: Text
    terms: list[Term] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_numbers(self) -> QuoteTerms:
        numbers = [t.term_no for t in self.terms]
        duplicates = sorted({n for n in numbers if numbers.count(n) > 1})
        if duplicates:
            raise ValueError(f"terms: term_no {duplicates} used more than once")
        return self


class RulesConfig(_Model):
    """All three configuration files, validated."""

    business_rules: BusinessRules
    company: Company
    quote_terms: QuoteTerms


# --- reading and error messages -------------------------------------------------------


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader that refuses duplicate keys (PyYAML keeps the last one silently)."""


def _no_duplicate_keys(loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"duplicate key '{key}'", key_node.start_mark
            )
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicate_keys)

_PLAIN_MESSAGES = {
    "missing": "is missing",
    "extra_forbidden": "is not a known key (check the spelling)",
    "string_too_short": "must not be empty",
    "too_short": "must contain at least one entry",
    "int_type": "must be a whole number without quotes",
    "bool_type": "must be true or false without quotes",
}


def _format_location(loc: tuple) -> str:
    path = ""
    for part in loc:
        path += f"[{part}]" if isinstance(part, int) else (f".{part}" if path else str(part))
    return path


def _plain(error: dict) -> str:
    message = _PLAIN_MESSAGES.get(error["type"], error["msg"])
    return message.removeprefix("Value error, ")


def read_yaml(path: Path) -> Any:
    """Read one YAML file; syntax errors are reported with file and line."""
    try:
        with path.open(encoding="utf-8") as f:
            return yaml.load(f, Loader=_UniqueKeyLoader)  # a SafeLoader: never runs code
    except FileNotFoundError as exc:
        raise RulesValidationError([f"config/{path.name}: file not found"]) from exc
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"line {mark.line + 1}" if mark else "unknown line"
        problem = getattr(exc, "problem", None) or str(exc)
        raise RulesValidationError([f"config/{path.name}: {where}: {problem}"]) from exc


def validate(model: type[BaseModel], data: Any, file_name: str) -> list[str]:
    """Validate data against a model; return plain-English error lines (empty = valid)."""
    try:
        model.model_validate(data)
    except ValidationError as exc:
        lines = []
        for error in exc.errors():
            where = _format_location(error["loc"])
            prefix = f"config/{file_name}: {where}: " if where else f"config/{file_name}: "
            lines.append(prefix + _plain(error))
        return lines
    return []


def load_rules_config(config_dir: Path = CONFIG_DIR) -> RulesConfig:
    """Read and validate all three files; raise RulesValidationError listing every problem."""
    files = {
        "business_rules": (BUSINESS_RULES_FILE, BusinessRules),
        "company": (COMPANY_FILE, Company),
        "quote_terms": (QUOTE_TERMS_FILE, QuoteTerms),
    }
    data: dict[str, Any] = {}
    errors: list[str] = []
    for key, (file_name, model) in files.items():
        try:
            data[key] = read_yaml(config_dir / file_name)
        except RulesValidationError as exc:
            errors.extend(exc.errors)
            continue
        errors.extend(validate(model, data[key], file_name))
    if errors:
        raise RulesValidationError(errors)
    return RulesConfig.model_validate(data)
