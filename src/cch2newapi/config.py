"""Runtime configuration management."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _dsn_scheme(dsn: str) -> str:
    return urlparse(dsn).scheme.lower()


def _is_postgres_dsn(dsn: str) -> bool:
    scheme = _dsn_scheme(dsn)
    return scheme.startswith("postgresql") or scheme.startswith("postgres")


def _is_mysql_dsn(dsn: str) -> bool:
    return _dsn_scheme(dsn).startswith("mysql")


@dataclass(frozen=True, slots=True)
class CliOverrides:
    """Overrides accepted by CLI and merged into settings."""

    source_dsn: str | None = None
    target_dsn: str | None = None
    batch_size: int | None = None
    since: datetime | None = None
    dry_run: bool | None = None
    include_deleted: bool | None = None
    source_table: str | None = None
    target_table: str | None = None
    default_group: str | None = None
    enabled_status: int | None = None
    disabled_status: int | None = None
    default_channel_type: int | None = None
    default_models: str | None = None
    default_test_model: str | None = None
    default_auto_ban: int | None = None

    def as_update_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


class SyncSettings(BaseSettings):
    """Configuration for PG providers -> MySQL channels sync."""

    model_config = SettingsConfigDict(
        env_prefix="CCH2NEWAPI_",
        env_file=".env",
        extra="ignore",
        case_sensitive=False,
    )

    source_dsn: str = Field(..., description="PostgreSQL DSN for CCH source database")
    target_dsn: str = Field(..., description="MySQL DSN for NewAPI target database")
    source_table: str = "public.providers"
    target_table: str = "channels"

    batch_size: int = 200
    since: datetime | None = None
    dry_run: bool = False
    include_deleted: bool = False

    enabled_status: int = 1
    disabled_status: int = 2

    default_channel_type: int = 1
    provider_type_mapping: dict[str, int] = Field(default_factory=dict)
    default_models: str = "gpt-5.2,gpt-5.3-codex,gpt-5.4,gpt-5.1-codex,gpt-5.1,gpt-5.2-codex"
    default_group: str = "default"
    default_test_model: str = "gpt-5.2"
    default_auto_ban: int = 1

    @field_validator("source_dsn")
    @classmethod
    def validate_source_dsn(cls, value: str) -> str:
        if not _is_postgres_dsn(value):
            raise ValueError("source_dsn must be a PostgreSQL DSN")
        return value

    @field_validator("target_dsn")
    @classmethod
    def validate_target_dsn(cls, value: str) -> str:
        if not _is_mysql_dsn(value):
            raise ValueError("target_dsn must be a MySQL DSN")
        return value

    @field_validator("batch_size")
    @classmethod
    def validate_batch_size(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("batch_size must be greater than 0")
        return value

    @field_validator("default_group")
    @classmethod
    def validate_default_group(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("default_group cannot be empty")
        return trimmed[:64]

    @field_validator("default_models")
    @classmethod
    def validate_default_models(cls, value: str) -> str:
        models = [item.strip() for item in value.split(",") if item.strip()]
        if not models:
            raise ValueError("default_models cannot be empty")
        return ",".join(models)

    @field_validator("default_test_model")
    @classmethod
    def validate_default_test_model(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("default_test_model cannot be empty")
        return trimmed

    @field_validator("default_auto_ban")
    @classmethod
    def validate_default_auto_ban(cls, value: int) -> int:
        if value not in (0, 1):
            raise ValueError("default_auto_ban must be 0 or 1")
        return value

    @model_validator(mode="after")
    def validate_status_config(self) -> "SyncSettings":
        if self.enabled_status == self.disabled_status:
            raise ValueError("enabled_status and disabled_status must be different")
        return self

    def provider_type_to_channel_type(self, provider_type: str) -> int:
        return self.provider_type_mapping.get(provider_type, self.default_channel_type)

    def with_overrides(self, overrides: CliOverrides) -> "SyncSettings":
        update_dict = overrides.as_update_dict()
        if not update_dict:
            return self
        merged = {**self.model_dump(), **update_dict}
        return SyncSettings.model_validate(merged)


def load_settings(overrides: CliOverrides | None = None) -> SyncSettings:
    """
    Load settings from environment, then apply CLI overrides.

    Raises:
        ValidationError: if environment/overrides are invalid.
    """

    settings = SyncSettings()
    if overrides is None:
        return settings
    return settings.with_overrides(overrides)


__all__ = [
    "CliOverrides",
    "SyncSettings",
    "ValidationError",
    "load_settings",
]
