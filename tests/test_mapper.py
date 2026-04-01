from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from cch2newapi.config import SyncSettings
from cch2newapi.mapper import (
    build_provider_tag,
    clip_text,
    compute_status,
    map_priority,
    normalize_base_url,
    provider_to_channel,
    resolve_models,
    to_epoch_seconds,
)
from cch2newapi.models import ProviderRecord


def _settings() -> SyncSettings:
    return SyncSettings(
        source_dsn="postgresql+psycopg://u:p@localhost:5432/cch",
        target_dsn="mysql+pymysql://u:p@localhost:3306/newapi",
        provider_type_mapping={"claude": 9},
    )


def _provider() -> ProviderRecord:
    return ProviderRecord(
        id=101,
        name="Claude Provider",
        description="provider description",
        url="https://api.example.com",
        key="secret-001",
        is_enabled=True,
        weight=1,
        priority=7,
        group_tag="default",
        provider_type="claude",
        model_redirects={"a": "b"},
        allowed_models=["claude-3-5-sonnet"],
        created_at=datetime(2026, 3, 20, 1, 2, 3, tzinfo=timezone.utc),
        updated_at=datetime(2026, 3, 20, 2, 3, 4, tzinfo=timezone.utc),
        deleted_at=None,
        proxy_url="http://proxy.internal:7890",
        proxy_fallback_to_direct=True,
        website_url="https://provider.example",
        favicon_url="https://provider.example/favicon.ico",
        limit_concurrent_sessions=3,
        tpm=1000,
        rpm=50,
        codex_reasoning_effort_preference="medium",
        active_time_start="09:00",
        active_time_end="18:00",
    )


def test_build_provider_tag() -> None:
    assert build_provider_tag(3) == "cch_provider_3"


def test_build_provider_tag_invalid() -> None:
    with pytest.raises(ValueError):
        build_provider_tag(0)


def test_clip_text() -> None:
    assert clip_text("  abc  ", 10) == "abc"
    assert clip_text("abcdef", 3) == "abc"
    assert clip_text("  ", 3, default="x") == "x"


def test_normalize_base_url() -> None:
    assert normalize_base_url("https://api.example.com/") == "https://api.example.com"
    assert normalize_base_url("https://api.example.com/v1////") == "https://api.example.com/v1"


def test_to_epoch_seconds() -> None:
    dt = datetime(1970, 1, 1, 0, 1, 0, tzinfo=timezone.utc)
    assert to_epoch_seconds(dt) == 60


def test_compute_status() -> None:
    assert compute_status(is_enabled=True, deleted_at=None, enabled_status=1, disabled_status=2) == 1
    assert compute_status(
        is_enabled=True,
        deleted_at=datetime.now(tz=timezone.utc),
        enabled_status=1,
        disabled_status=2,
    ) == 2


def test_map_priority() -> None:
    assert map_priority(0) == 100
    assert map_priority(7) == 93
    assert map_priority(100) == 0
    assert map_priority(101) == 0
    assert map_priority(-1) == 100


def test_provider_to_channel_success() -> None:
    payload = provider_to_channel(_provider(), _settings())

    assert payload.tag == "cch_provider_101"
    assert payload.channel_type == 9
    assert payload.status == 1
    assert payload.group_name == "default"
    assert payload.base_url == "https://api.example.com"
    assert payload.models == "claude-3-5-sonnet"
    assert payload.model_mapping is not None
    assert payload.channel_info is not None
    assert payload.priority == 93
    assert payload.test_model == "gpt-5.2"
    assert payload.setting is not None
    assert payload.settings is not None
    assert payload.param_override is not None
    assert payload.other is not None
    assert payload.status_code_mapping == ""
    assert payload.used_quota == 0
    assert payload.other_info is not None


def test_provider_to_channel_required_field_error() -> None:
    invalid = replace(_provider(), key="   ")

    with pytest.raises(ValueError):
        provider_to_channel(invalid, _settings())


def test_provider_to_channel_use_default_models_when_empty() -> None:
    provider = replace(_provider(), allowed_models=None)

    payload = provider_to_channel(provider, _settings())

    assert payload.models == "gpt-5.2,gpt-5.3-codex,gpt-5.4,gpt-5.1-codex,gpt-5.1,gpt-5.2-codex"
    assert payload.test_model == "gpt-5.2"


def test_provider_to_channel_trims_trailing_slash_in_base_url() -> None:
    provider = replace(_provider(), url="https://api.example.com/v1/")

    payload = provider_to_channel(provider, _settings())

    assert payload.base_url == "https://api.example.com/v1"


def test_resolve_models() -> None:
    default_models = "a,b,c"

    assert resolve_models(None, default_models) == default_models
    assert resolve_models("", default_models) == default_models
    assert resolve_models(["a", "b"], default_models) == "a,b"
