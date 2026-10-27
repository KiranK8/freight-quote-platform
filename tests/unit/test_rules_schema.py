"""Unit tests for the validation of the business rule configuration files.

Each wrong case changes one thing in a temporary copy of the real files and checks that
the validator reports it with the file name and a clear message.
"""

import shutil
from pathlib import Path

import pytest

from common.config import CONFIG_DIR
from common.rules_schema import RulesValidationError, load_rules_config


def copy_config(tmp_path: Path) -> Path:
    for f in CONFIG_DIR.glob("*.yaml"):
        shutil.copy(f, tmp_path)
    return tmp_path


def replace_in(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"text to replace not found in {path.name}: {old!r}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_real_configuration_is_valid():
    config = load_rules_config()
    assert config.company.name
    assert config.business_rules.conversion_rules["CBM_TO_KG"].versions
    assert len(config.quote_terms.terms) >= 1


# (case id, file, text to replace, replacement, expected file in message, expected message part)
WRONG_CASES = [
    (
        "decimal_comma",
        "business_rules.yaml",
        "        value: 2.4\n",
        '        value: "2,4"\n',
        "conversion_rules.LDM_DIVISOR.versions[0].value",
        "must be a number written with a dot as decimal separator",
    ),
    (
        "value_out_of_range",
        "business_rules.yaml",
        "        value: 250\n",
        "        value: 2500\n",
        "conversion_rules.CBM_TO_KG.versions[0].value",
        "2500 is outside the allowed range 100-500",
    ),
    (
        "overlapping_periods",
        "business_rules.yaml",
        "        valid_to: 2021-01-01\n        rate: 16\n",
        "        valid_to: 2021-02-01\n        rate: 16\n",
        "vat_rates.DE",
        "(overlap)",
    ),
    (
        "service_limits_not_increasing",
        "business_rules.yaml",
        "        max_chargeable_kg: 15000\n",
        "        max_chargeable_kg: 2000\n",
        "service_type_rules",
        "max_chargeable_kg must increase GROUPAGE < PART_LOAD < FTL",
    ),
    (
        "band_gap",
        "business_rules.yaml",
        "{code: KG_1000, from: 500, to: 1000}",
        "{code: KG_1000, from: 501, to: 1000}",
        "weight_bands.GROUPAGE",
        "gap between band KG_0500",
    ),
    (
        "percentiles_reversed",
        "business_rules.yaml",
        "      low_percentile: 10\n",
        "      low_percentile: 95\n",
        "history_rules.versions[0]",
        "0 < low < high < 100",
    ),
    (
        "german_date",
        "business_rules.yaml",
        "      - valid_from: 2024-01-01\n        valid_to: null\n        value: 250\n",
        "      - valid_from: 01.01.2024\n        valid_to: null\n        value: 250\n",
        "conversion_rules.CBM_TO_KG.versions[0].valid_from",
        "must be a date written as YYYY-MM-DD",
    ),
    (
        "term_without_english",
        "quote_terms.yaml",
        '    en: "The diesel surcharge follows the diesel floater of the month before the '
        'pickup date."\n',
        "",
        "terms[2].en",
        "is missing",
    ),
    (
        "unquoted_postcode",
        "company.yaml",
        'postal_code: "10115"',
        "postal_code: 01067",
        "address.postal_code",
        "must be written in quotes",
    ),
    (
        "zone_band_gap",
        "business_rules.yaml",
        "{zone: 3, km_from: 200, km_to: 300}",
        "{zone: 3, km_from: 210, km_to: 300}",
        "zone_bands.STANDARD.versions[0]",
        "gap between zone 2 (up to 200 km) and zone 3 (from 210 km)",
    ),
    (
        "zone_numbers_not_in_order",
        "business_rules.yaml",
        "{zone: 2, km_from: 100, km_to: 200}",
        "{zone: 3, km_from: 100, km_to: 200}",
        "zone_bands.STANDARD.versions[0]",
        "zone numbers must be 1, 2, 3, ... in order",
    ),
    (
        "last_zone_not_open",
        "business_rules.yaml",
        "{zone: 8, km_from: 800, km_to: null}",
        "{zone: 8, km_from: 800, km_to: 1000}",
        "zone_bands.STANDARD.versions[0]",
        "must be open-ended",
    ),
    (
        "duplicate_key",
        "business_rules.yaml",
        "  TRUCK_LDM:\n",
        "  CBM_TO_KG:\n",
        "line",
        "duplicate key 'CBM_TO_KG'",
    ),
]


@pytest.mark.parametrize(
    ("file_name", "old", "new", "where", "message"),
    [case[1:] for case in WRONG_CASES],
    ids=[case[0] for case in WRONG_CASES],
)
def test_wrong_value_is_reported_clearly(tmp_path, file_name, old, new, where, message):
    config_dir = copy_config(tmp_path)
    replace_in(config_dir / file_name, old, new)
    with pytest.raises(RulesValidationError) as exc_info:
        load_rules_config(config_dir)
    errors = exc_info.value.errors
    matching = [e for e in errors if e.startswith(f"config/{file_name}") and message in e]
    assert matching, f"expected '{message}' for config/{file_name}, got: {errors}"
    assert where in matching[0]


def test_errors_of_several_files_are_reported_together(tmp_path):
    config_dir = copy_config(tmp_path)
    replace_in(config_dir / "business_rules.yaml", "        value: 250\n", "        value: 2500\n")
    replace_in(config_dir / "company.yaml", 'postal_code: "10115"', 'postal_code: "1011"')
    with pytest.raises(RulesValidationError) as exc_info:
        load_rules_config(config_dir)
    files = {e.split(":")[0] for e in exc_info.value.errors}
    assert files == {"config/business_rules.yaml", "config/company.yaml"}


def test_missing_file_is_reported(tmp_path):
    config_dir = copy_config(tmp_path)
    (config_dir / "quote_terms.yaml").unlink()
    with pytest.raises(RulesValidationError, match="quote_terms.yaml: file not found"):
        load_rules_config(config_dir)
