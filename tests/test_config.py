"""Tests for the configuration files and the configuration loader."""

from decimal import Decimal

import pytest
from dotenv import dotenv_values

from common.config import (
    PROJECT_ROOT,
    REQUIRED_ENV_KEYS,
    ConfigError,
    load_company,
    load_env,
)


def test_company_name_present():
    company = load_company()
    assert company["name"].strip() != ""


def test_company_currency_is_eur():
    assert load_company()["currency"] == "EUR"


def test_company_default_vat_rate_is_19():
    assert Decimal(str(load_company()["default_vat_rate"])) == Decimal("19")


def test_env_example_contains_all_required_keys():
    keys = dotenv_values(PROJECT_ROOT / ".env.example").keys()
    missing = [key for key in REQUIRED_ENV_KEYS if key not in keys]
    assert missing == []


def test_load_env_reports_missing_value(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("POSTGRES_HOST=localhost\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="POSTGRES_PORT"):
        load_env(env_file)


def test_load_company_reports_missing_field(tmp_path):
    (tmp_path / "company.yaml").write_text('name: "Test GmbH"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="currency"):
        load_company(tmp_path)
