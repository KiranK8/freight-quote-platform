"""Configuration loader.

Reads two kinds of settings:
- environment values from the .env file (secrets, machine-specific values)
- YAML files from the config/ folder (business and company settings)

Every loader checks that the required values exist and stops with a clear
message if something is missing, instead of failing later somewhere else.
"""

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import dotenv_values

# Project root = the folder above common/
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
ENV_FILE = PROJECT_ROOT / ".env"

REQUIRED_ENV_KEYS = (
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "INGEST_PASSWORD",
    "DBT_PASSWORD",
    "API_PASSWORD",
    "REPORT_PASSWORD",
    "APP_ENV",
    "TZ",
    # login (phase 11)
    "KEYCLOAK_HOSTNAME",
    "KEYCLOAK_DB_PASSWORD",
    "KEYCLOAK_ADMIN_USER",
    "KEYCLOAK_ADMIN_PASSWORD",
    "KEYCLOAK_TEST_PASSWORD",
    # e-mail and automation (phase 12)
    "SALES_EMAIL",
    "ANALYST_EMAIL",
    "ADMIN_EMAIL",
    "PUBLIC_BASE_URL",
    "AIRFLOW_DB_PASSWORD",
    "AIRFLOW_ADMIN_USER",
    "AIRFLOW_ADMIN_PASSWORD",
    "AIRFLOW_FERNET_KEY",
    "AIRFLOW_SECRET_KEY",
)

# Dotted keys point into nested YAML sections, e.g. "address.city".
REQUIRED_COMPANY_KEYS = (
    "valid_from",
    "name",
    "address.street",
    "address.postal_code",
    "address.city",
    "address.country",
    "vat_id",
    "contact_email",
    "logo_path",
)


class ConfigError(Exception):
    """Raised when a configuration file or value is missing."""


def _missing_keys(data: dict[str, Any], keys: tuple[str, ...]) -> list[str]:
    """Return the keys that are absent or empty in data (dotted keys allowed)."""
    missing = []
    for key in keys:
        value: Any = data
        for part in key.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if value is None or str(value).strip() == "":
            missing.append(key)
    return missing


def load_env(env_file: Path = ENV_FILE) -> dict[str, str]:
    """Load the .env file and return the required values.

    Variables set in the process environment win over the file (phase 12: containers set
    POSTGRES_HOST=db); without a file every required key must come from the environment.
    Raises ConfigError if the file is missing and the environment is incomplete, or if any
    required key is missing or empty.
    """
    from_environment = {k: os.environ[k] for k in REQUIRED_ENV_KEYS if os.environ.get(k)}
    if not env_file.is_file() and len(from_environment) < len(REQUIRED_ENV_KEYS):
        raise ConfigError(
            f"Environment file not found: {env_file}\n"
            "Copy .env.example to .env and fill in your local values."
        )
    values = {**(dotenv_values(env_file) if env_file.is_file() else {}), **from_environment}
    missing = _missing_keys(values, REQUIRED_ENV_KEYS)
    if missing:
        raise ConfigError(f"Missing values in {env_file.name}: {', '.join(missing)}")
    return {key: values[key] for key in REQUIRED_ENV_KEYS}


def stack_name(env_file: Path = ENV_FILE) -> str:
    """Prefix of the container names (STACK_NAME, see docker-compose.yml); default freight."""
    file_value = dotenv_values(env_file).get("STACK_NAME") if env_file.is_file() else None
    return os.environ.get("STACK_NAME") or file_value or "freight"


def load_yaml(name: str, config_dir: Path = CONFIG_DIR) -> dict[str, Any]:
    """Load config/<name>.yaml and return its content as a dictionary."""
    path = config_dir / f"{name}.yaml"
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ConfigError(f"Config file is empty or not a key/value mapping: {path}")
    return data


def load_company(config_dir: Path = CONFIG_DIR) -> dict[str, Any]:
    """Load config/company.yaml and check that all required fields are present."""
    data = load_yaml("company", config_dir)
    missing = _missing_keys(data, REQUIRED_COMPANY_KEYS)
    if missing:
        raise ConfigError(f"Missing values in company.yaml: {', '.join(missing)}")
    return data
