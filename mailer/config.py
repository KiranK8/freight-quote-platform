"""Mailer settings from the environment (.env); the database comes from the API settings."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from quote_api.config import ROOT


class MailerSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", env_ignore_empty=True, extra="ignore"
    )

    smtp_host: str = "mailpit"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    mail_from: str | None = Field(
        default=None, description="Sender address; empty: the company e-mail (config/company.yaml)"
    )
    sales_email: str
    analyst_email: str
    admin_email: str
    public_base_url: str = Field(description="Address of the website in links, no trailing /")
    mailer_interval_seconds: int = Field(default=30, ge=1)
    mailer_max_attempts: int = Field(default=5, ge=1)
    mailer_batch_size: int = Field(default=20, ge=1, le=500)
