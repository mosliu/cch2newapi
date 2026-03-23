"""Mapping logic from CCH providers to NewAPI channels."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from .config import SyncSettings
from .models import ChannelPayload, ProviderRecord

MAX_NAME = 191
MAX_BASE_URL = 191
MAX_GROUP = 64
MAX_REMARK = 255


def build_provider_tag(provider_id: int) -> str:
    """Build application-level idempotency key for target `channels.tag`."""
    if provider_id <= 0:
        raise ValueError("provider_id must be greater than 0")
    return f"cch_provider_{provider_id}"


def clip_text(value: str | None, max_length: int, default: str | None = None) -> str | None:
    """Trim and clip text; fallback to default when value is blank."""
    if value is None:
        return default

    trimmed = value.strip()
    if not trimmed:
        return default
    if len(trimmed) <= max_length:
        return trimmed
    return trimmed[:max_length]


def normalize_base_url(value: str) -> str:
    """Normalize base url before persistence."""
    parsed = urlsplit(value)
    if parsed.scheme and parsed.netloc:
        normalized_path = parsed.path.rstrip("/")
        return urlunsplit((parsed.scheme, parsed.netloc, normalized_path, parsed.query, parsed.fragment))

    # Keep a safe fallback for non-standard urls.
    return value.rstrip("/") or value


def to_epoch_seconds(value: datetime | None) -> int | None:
    """Convert datetime to UTC epoch seconds."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return int(value.timestamp())


def _json_default(value: Any) -> str:
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def safe_json_dumps(value: Any) -> str | None:
    """Serialize to JSON string, returning None when input is None."""
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, default=_json_default)


def resolve_models(models_value: Any, default_models: str) -> str:
    """Resolve channels.models from source models value with config fallback."""
    if models_value is None:
        return default_models
    if isinstance(models_value, str):
        trimmed = models_value.strip()
        return trimmed or default_models
    if isinstance(models_value, list | tuple | set):
        models = [str(item).strip() for item in models_value if str(item).strip()]
        return ",".join(models) if models else default_models
    # Unknown shape: keep compatibility by JSON serializing, then fallback if empty-like.
    serialized = safe_json_dumps(models_value)
    if serialized is None or serialized in ("", "[]", "{}"):
        return default_models
    return serialized


def compute_status(
    *,
    is_enabled: bool,
    deleted_at: datetime | None,
    enabled_status: int,
    disabled_status: int,
) -> int:
    """Map provider enabled/deleted flags to target channel status code."""
    if deleted_at is not None:
        return disabled_status
    return enabled_status if is_enabled else disabled_status


def map_priority(source_priority: int) -> int:
    """Map CCH priority to NewAPI priority scale."""
    mapped = 100 - source_priority
    if mapped < 0:
        return 0
    if mapped > 100:
        return 100
    return mapped


def provider_to_channel(provider: ProviderRecord, settings: SyncSettings) -> ChannelPayload:
    """
    Convert one provider row into target channels payload.

    Raises:
        ValueError: if required source fields are invalid.
    """

    name = clip_text(provider.name, MAX_NAME)
    raw_base_url = clip_text(provider.url, 65535, default="") or ""
    base_url = clip_text(normalize_base_url(raw_base_url), MAX_BASE_URL, default="")
    key_value = clip_text(provider.key, 65535)

    if not name:
        raise ValueError(f"provider {provider.id} has empty name")
    if not base_url:
        raise ValueError(f"provider {provider.id} has empty url")
    if not key_value:
        raise ValueError(f"provider {provider.id} has empty key")

    channel_info = {
        "source": "cch.providers",
        "provider_id": provider.id,
        "provider_type": provider.provider_type,
        "provider_vendor_id": provider.provider_vendor_id,
        "cost_multiplier": str(provider.cost_multiplier) if provider.cost_multiplier is not None else None,
        "limits": {
            "limit_5h_usd": str(provider.limit_5h_usd) if provider.limit_5h_usd is not None else None,
            "limit_daily_usd": str(provider.limit_daily_usd) if provider.limit_daily_usd is not None else None,
            "limit_weekly_usd": str(provider.limit_weekly_usd) if provider.limit_weekly_usd is not None else None,
            "limit_monthly_usd": str(provider.limit_monthly_usd) if provider.limit_monthly_usd is not None else None,
            "limit_total_usd": str(provider.limit_total_usd) if provider.limit_total_usd is not None else None,
        },
        "source_timestamps": {
            "created_at": provider.created_at.isoformat() if provider.created_at else None,
            "updated_at": provider.updated_at.isoformat() if provider.updated_at else None,
            "deleted_at": provider.deleted_at.isoformat() if provider.deleted_at else None,
        },
    }

    return ChannelPayload(
        channel_type=settings.provider_type_to_channel_type(provider.provider_type),
        key=key_value,
        status=compute_status(
            is_enabled=provider.is_enabled,
            deleted_at=provider.deleted_at,
            enabled_status=settings.enabled_status,
            disabled_status=settings.disabled_status,
        ),
        name=name,
        weight=max(provider.weight, 0),
        created_time=to_epoch_seconds(provider.created_at),
        base_url=base_url,
        models=resolve_models(provider.allowed_models, settings.default_models),
        group_name=clip_text(provider.group_tag, MAX_GROUP, default=settings.default_group) or settings.default_group,
        model_mapping=safe_json_dumps(provider.model_redirects),
        priority=map_priority(provider.priority),
        tag=build_provider_tag(provider.id),
        remark=clip_text(provider.description, MAX_REMARK),
        channel_info=safe_json_dumps(channel_info),
        settings=None,
        test_model=settings.default_test_model,
        auto_ban=settings.default_auto_ban,
        other_info=None,
    )


__all__ = [
    "MAX_BASE_URL",
    "MAX_GROUP",
    "MAX_NAME",
    "MAX_REMARK",
    "build_provider_tag",
    "clip_text",
    "compute_status",
    "map_priority",
    "normalize_base_url",
    "provider_to_channel",
    "resolve_models",
    "safe_json_dumps",
    "to_epoch_seconds",
]
