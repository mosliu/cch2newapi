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
MAX_STATUS_CODE_MAPPING = 1024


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


def _compact_dict(payload: dict[str, Any]) -> dict[str, Any]:
    compact: dict[str, Any] = {}
    for key, value in payload.items():
        if value is None:
            continue
        if value == {} or value == []:
            continue
        compact[key] = value
    return compact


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


def build_setting_payloads(provider: ProviderRecord) -> tuple[str | None, str | None, str | None, str | None, str | None]:
    """Build DDL-aligned channel setting payloads from provider configuration."""
    operational_settings = _compact_dict(
        {
            "proxy_url": provider.proxy_url,
            "proxy_fallback_to_direct": provider.proxy_fallback_to_direct,
            "daily_reset_mode": provider.daily_reset_mode,
            "daily_reset_time": provider.daily_reset_time,
            "max_retry_attempts": provider.max_retry_attempts,
            "cache_ttl_preference": provider.cache_ttl_preference,
            "context_1m_preference": provider.context_1m_preference,
            "preserve_client_ip": provider.preserve_client_ip,
            "swap_cache_ttl_billing": provider.swap_cache_ttl_billing,
            "timeouts_ms": _compact_dict(
                {
                    "first_byte_timeout_streaming_ms": provider.first_byte_timeout_streaming_ms,
                    "streaming_idle_timeout_ms": provider.streaming_idle_timeout_ms,
                    "request_timeout_non_streaming_ms": provider.request_timeout_non_streaming_ms,
                }
            ),
            "active_time_window": _compact_dict(
                {
                    "start": provider.active_time_start,
                    "end": provider.active_time_end,
                }
            ),
        }
    )
    param_override = _compact_dict(
        {
            "limit_concurrent_sessions": provider.limit_concurrent_sessions,
            "tpm": provider.tpm,
            "rpm": provider.rpm,
            "rpd": provider.rpd,
            "cc": provider.cc,
            "anthropic_max_tokens_preference": provider.anthropic_max_tokens_preference,
            "anthropic_thinking_budget_preference": provider.anthropic_thinking_budget_preference,
            "gemini_google_search_preference": provider.gemini_google_search_preference,
            "codex_reasoning_effort_preference": provider.codex_reasoning_effort_preference,
            "codex_reasoning_summary_preference": provider.codex_reasoning_summary_preference,
            "codex_text_verbosity_preference": provider.codex_text_verbosity_preference,
            "codex_parallel_tool_calls_preference": provider.codex_parallel_tool_calls_preference,
            "codex_service_tier_preference": provider.codex_service_tier_preference,
            "anthropic_adaptive_thinking": provider.anthropic_adaptive_thinking,
            "group_priorities": provider.group_priorities,
        }
    )
    full_settings = _compact_dict(
        {
            "operational": operational_settings,
            "param_override": param_override,
            "network": _compact_dict(
                {
                    "mcp_passthrough_type": provider.mcp_passthrough_type,
                    "mcp_passthrough_url": provider.mcp_passthrough_url,
                    "codex_instructions_strategy": provider.codex_instructions_strategy,
                }
            ),
            "client_controls": _compact_dict(
                {
                    "allowed_clients": provider.allowed_clients,
                    "blocked_clients": provider.blocked_clients,
                }
            ),
            "limits": _compact_dict(
                {
                    "cost_multiplier": provider.cost_multiplier,
                    "limit_5h_usd": provider.limit_5h_usd,
                    "limit_daily_usd": provider.limit_daily_usd,
                    "limit_weekly_usd": provider.limit_weekly_usd,
                    "limit_monthly_usd": provider.limit_monthly_usd,
                    "limit_total_usd": provider.limit_total_usd,
                    "limit_concurrent_sessions": provider.limit_concurrent_sessions,
                    "tpm": provider.tpm,
                    "rpm": provider.rpm,
                    "rpd": provider.rpd,
                    "cc": provider.cc,
                }
            ),
        }
    )
    other_payload = _compact_dict(
        {
            "website_url": provider.website_url,
            "favicon_url": provider.favicon_url,
            "provider_vendor_id": provider.provider_vendor_id,
            "total_cost_reset_at": provider.total_cost_reset_at.isoformat() if provider.total_cost_reset_at else None,
        }
    )
    return (
        safe_json_dumps(operational_settings),
        safe_json_dumps(full_settings),
        safe_json_dumps(param_override),
        None,
        safe_json_dumps(other_payload),
    )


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
        "circuit_breaker": _compact_dict(
            {
                "failure_threshold": provider.circuit_breaker_failure_threshold,
                "open_duration": provider.circuit_breaker_open_duration,
                "half_open_success_threshold": provider.circuit_breaker_half_open_success_threshold,
            }
        ),
        "proxy": _compact_dict(
            {
                "proxy_url": provider.proxy_url,
                "proxy_fallback_to_direct": provider.proxy_fallback_to_direct,
            }
        ),
        "visual": _compact_dict(
            {
                "website_url": provider.website_url,
                "favicon_url": provider.favicon_url,
            }
        ),
    }
    setting_value, settings_value, param_override_value, header_override_value, other_value = build_setting_payloads(provider)
    other_info = safe_json_dumps(
        {
            "sync": {
                "provider_id": provider.id,
                "provider_type": provider.provider_type,
                "synced_at": datetime.now(tz=timezone.utc).isoformat(),
            },
            "provider_snapshot": _compact_dict(
                {
                    "website_url": provider.website_url,
                    "favicon_url": provider.favicon_url,
                    "provider_vendor_id": provider.provider_vendor_id,
                    "allowed_clients": provider.allowed_clients,
                    "blocked_clients": provider.blocked_clients,
                }
            ),
        }
    )

    return ChannelPayload(
        channel_type=settings.provider_type_to_channel_type(provider.provider_type),
        key=key_value,
        open_ai_organization=None,
        test_model=settings.default_test_model,
        status=compute_status(
            is_enabled=provider.is_enabled,
            deleted_at=provider.deleted_at,
            enabled_status=settings.enabled_status,
            disabled_status=settings.disabled_status,
        ),
        name=name,
        weight=max(provider.weight, 0),
        created_time=to_epoch_seconds(provider.created_at),
        test_time=None,
        response_time=None,
        base_url=base_url,
        other=other_value,
        balance=None,
        balance_updated_time=None,
        models=resolve_models(provider.allowed_models, settings.default_models),
        group_name=clip_text(provider.group_tag, MAX_GROUP, default=settings.default_group) or settings.default_group,
        used_quota=0,
        model_mapping=safe_json_dumps(provider.model_redirects),
        status_code_mapping=clip_text("", MAX_STATUS_CODE_MAPPING, default=""),
        priority=map_priority(provider.priority),
        auto_ban=settings.default_auto_ban,
        other_info=other_info,
        tag=build_provider_tag(provider.id),
        setting=setting_value,
        param_override=param_override_value,
        header_override=header_override_value,
        remark=clip_text(provider.description, MAX_REMARK),
        channel_info=safe_json_dumps(channel_info),
        settings=settings_value,
    )


__all__ = [
    "MAX_BASE_URL",
    "MAX_GROUP",
    "MAX_NAME",
    "MAX_REMARK",
    "build_provider_tag",
    "clip_text",
    "compute_status",
    "build_setting_payloads",
    "map_priority",
    "normalize_base_url",
    "provider_to_channel",
    "resolve_models",
    "safe_json_dumps",
    "to_epoch_seconds",
]
