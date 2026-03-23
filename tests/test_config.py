from __future__ import annotations

import pytest
from pydantic import ValidationError

from cch2newapi.config import CliOverrides, load_settings


def _base_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CCH2NEWAPI_SOURCE_DSN", "postgresql+psycopg://u:p@localhost:5432/cch")
    monkeypatch.setenv("CCH2NEWAPI_TARGET_DSN", "mysql+pymysql://u:p@localhost:3306/newapi")
    monkeypatch.setenv("CCH2NEWAPI_BATCH_SIZE", "200")
    monkeypatch.setenv("CCH2NEWAPI_DEFAULT_CHANNEL_TYPE", "1")


def test_load_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)

    settings = load_settings()

    assert settings.source_table == "public.providers"
    assert settings.target_table == "channels"
    assert settings.batch_size == 200
    assert settings.default_channel_type == 1
    assert settings.default_models == "gpt-5.2,gpt-5.3-codex,gpt-5.4,gpt-5.1-codex,gpt-5.1,gpt-5.2-codex"
    assert settings.default_test_model == "gpt-5.2"


def test_load_settings_invalid_source_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CCH2NEWAPI_SOURCE_DSN", "mysql+pymysql://u:p@localhost:3306/cch")
    monkeypatch.setenv("CCH2NEWAPI_TARGET_DSN", "mysql+pymysql://u:p@localhost:3306/newapi")

    with pytest.raises(ValidationError):
        load_settings()


def test_overrides_take_effect(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)
    overrides = CliOverrides(
        batch_size=20,
        dry_run=True,
        default_channel_type=3,
        default_models="m1,m2",
        default_test_model="m1",
    )

    settings = load_settings(overrides=overrides)

    assert settings.batch_size == 20
    assert settings.dry_run is True
    assert settings.default_channel_type == 3
    assert settings.default_models == "m1,m2"
    assert settings.default_test_model == "m1"


def test_status_codes_must_be_different(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)
    monkeypatch.setenv("CCH2NEWAPI_ENABLED_STATUS", "1")
    monkeypatch.setenv("CCH2NEWAPI_DISABLED_STATUS", "1")

    with pytest.raises(ValidationError):
        load_settings()


def test_override_revalidated(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)
    overrides = CliOverrides(batch_size=0)

    with pytest.raises(ValidationError):
        load_settings(overrides=overrides)


def test_default_models_cannot_be_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)
    monkeypatch.setenv("CCH2NEWAPI_DEFAULT_MODELS", " , ")

    with pytest.raises(ValidationError):
        load_settings()
