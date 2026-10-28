"""Settings of the quote API, read and checked once at start-up (decision 101).

Sources, strongest first: environment variables, the .env file, config/api.yaml.
- .env / environment: APP_ENV, POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, API_PASSWORD,
  API_LOG_SALT (secrets never in YAML)
- config/api.yaml: everything else, nested under "api"; override one value with
  API__<KEY> or API__<SECTION>__<KEY>, e.g. API__RATE_LIMITS__CUSTOMER=100000/hour

A wrong or missing value stops the start with a message naming the setting. A fixed date
in production is refused. Login: Keycloak tokens only (phase 11; the development login
X-Dev-User of phases 9-10 is gone).
"""

from __future__ import annotations

import datetime as dt
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
LIMIT_RE = r"^[0-9]+ ?/ ?(second|minute|hour|day)$"


class ConfigurationError(RuntimeError):
    """The settings are wrong; the message names every problem."""


class RateLimits(BaseModel):
    enabled: bool = True
    guest: str = Field(default="10/hour", pattern=LIMIT_RE)
    customer: str = Field(default="120/hour", pattern=LIMIT_RE)
    postcode: str = Field(default="60/minute", pattern=LIMIT_RE)


class AuthOptions(BaseModel):
    """Keycloak tokens (decision 118). The issuer is the public address of the realm; the
    keys are fetched inside the compose network."""

    issuer: str = "https://localhost:8443/auth/realms/freight"
    jwks_url: str = "http://keycloak:8080/auth/realms/freight/protocol/openid-connect/certs"
    audience: str = "quote-api"
    leeway_seconds: int = Field(default=30, ge=0, le=300)
    jwks_cache_seconds: int = Field(default=300, ge=10, le=86400)


class DocumentOptions(BaseModel):
    """Quote documents (decision 120): generated files below this folder."""

    folder: Path = ROOT / "quotes"


class ApiOptions(BaseModel):
    auth: AuthOptions = Field(default_factory=AuthOptions)
    documents: DocumentOptions = Field(default_factory=DocumentOptions)
    trusted_proxies: list[str] = Field(default_factory=list)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    max_body_bytes: int = Field(default=262144, ge=1024, le=10_485_760)
    rate_limits: RateLimits = Field(default_factory=RateLimits)
    pool_min_size: int = Field(default=2, ge=1, le=50)
    pool_max_size: int = Field(default=10, ge=1, le=100)
    pool_timeout_seconds: float = Field(default=3, gt=0, le=60)
    cache_max_entries: int = Field(default=32, ge=1, le=1000)
    build_check_seconds: float = Field(default=5, ge=0, le=3600)
    docs_environments: list[Literal["dev", "test", "prod"]] = Field(default_factory=lambda: ["dev"])
    time_zone: str = "Europe/Berlin"
    fixed_today: dt.date | None = None
    office_start: dt.time = dt.time(8, 0)
    office_end: dt.time = dt.time(17, 0)
    review_target_hours: float = Field(default=4, gt=0, le=200)

    @model_validator(mode="after")
    def _pool(self) -> ApiOptions:
        if self.pool_min_size > self.pool_max_size:
            raise ValueError("pool_min_size must not be larger than pool_max_size")
        if self.office_start >= self.office_end:
            raise ValueError("office_start must be before office_end")
        return self


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        env_ignore_empty=True,
        extra="ignore",
    )

    app_env: Literal["dev", "test", "prod"]
    postgres_host: str
    postgres_port: int = Field(ge=1, le=65535)
    postgres_db: str
    api_db_user: str = "api_user"
    api_password: SecretStr
    api_log_salt: SecretStr = Field(min_length=16, description="Salt for hashing client IPs")
    api: ApiOptions = Field(default_factory=ApiOptions)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return init_settings, env_settings, dotenv_settings, _ApiYaml(settings_cls)

    @model_validator(mode="after")
    def _safety(self) -> Settings:
        if self.api.fixed_today is not None and self.app_env == "prod":
            raise ValueError("fixed_today is not allowed with APP_ENV=prod")
        return self

    @property
    def conninfo(self) -> str:
        return (
            f"host={self.postgres_host} port={self.postgres_port} dbname={self.postgres_db} "
            f"user={self.api_db_user} password={self.api_password.get_secret_value()} "
            f"application_name=quote_api connect_timeout=3"
        )

    @property
    def docs_enabled(self) -> bool:
        return self.app_env in self.api.docs_environments


API_YAML = ROOT / "config" / "api.yaml"


class _ApiYaml(PydanticBaseSettingsSource):
    """config/api.yaml is the "api" section (weakest source; environment values win)."""

    def get_field_value(self, field, field_name):  # noqa: ANN001 - required by the base class
        return None, field_name, False

    def __call__(self) -> dict:
        if not API_YAML.is_file():
            return {}
        data = yaml.safe_load(API_YAML.read_text(encoding="utf-8")) or {}
        return {"api": data}


def load_settings(**overrides) -> Settings:
    """Read and check the settings; ConfigurationError with every problem in plain words."""
    try:
        return Settings(**overrides)
    except ValidationError as exc:
        problems = []
        for e in exc.errors():
            where = ".".join(str(p) for p in e["loc"]) or "settings"
            problems.append(f"  - {where}: {e['msg']}")
        raise ConfigurationError(
            "The quote API cannot start, the settings are wrong:\n" + "\n".join(problems)
        ) from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
