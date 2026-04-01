"""Application-level configuration loaded from ``config.yaml``."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator


def _clean_string_list(values: list[str] | None) -> list[str]:
    """Normalize string arrays loaded from YAML."""
    if not values:
        return []
    return [str(item).strip() for item in values if str(item).strip()]


class WebConfig(BaseModel):
    """Frontend and server defaults."""

    title: str = "CCH / NewAPI Control Center"
    host: str = "127.0.0.1"
    port: int = Field(8000, ge=1, le=65535)


class HealthTagConfig(BaseModel):
    """Tag names used for automated channel-health annotations."""

    unavailable: str = "不可用"
    stream_only: str = "仅流式"
    response_only: str = "仅response"


class TestingConfig(BaseModel):
    """Default channel-testing behavior."""

    match_models: list[str] = Field(default_factory=lambda: ["gpt-5.2"])
    request_models: list[str] = Field(default_factory=lambda: ["gpt-5.2", "gpt-5.4"])
    timeout_seconds: float = Field(15.0, gt=0)
    max_channels_per_run: int = Field(50, gt=0)
    max_concurrency: int = Field(20, gt=0)
    skip_recent_minutes: int = Field(0, ge=0)
    timestamp_tag_prefix: str = "tested_at:"
    verify_ssl: bool = True
    chat_path: str = "/chat/completions"
    responses_path: str = "/responses"
    system_prompt: str = "You are a health-check assistant."
    user_prompt: str = "Reply with a short OK token."
    health_tags: HealthTagConfig = Field(default_factory=HealthTagConfig)

    @field_validator("match_models", "request_models", mode="before")
    @classmethod
    def validate_model_lists(cls, value: list[str] | None) -> list[str]:
        return _clean_string_list(value)


class PathsConfig(BaseModel):
    """Default paths for runtime assets and supporting docs."""

    log_path: str = "logs/cch2newapi.log"
    plan_path: str = "docs/prd-implementation-plan.md"
    question_log_path: str = "docs/prd-open-questions.md"


class AppConfig(BaseModel):
    """Structured application configuration for the control center."""

    web: WebConfig = Field(default_factory=WebConfig)
    testing: TestingConfig = Field(default_factory=TestingConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)


def load_app_config(path: str | Path = "config.yaml") -> AppConfig:
    """Load ``config.yaml`` when present, otherwise return defaults."""
    config_path = Path(path)
    if not config_path.exists():
        return AppConfig()

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"config file must contain a mapping: {config_path}")

    return AppConfig.model_validate(raw)


__all__ = [
    "AppConfig",
    "HealthTagConfig",
    "PathsConfig",
    "TestingConfig",
    "WebConfig",
    "load_app_config",
]
