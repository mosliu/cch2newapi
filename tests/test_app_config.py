from __future__ import annotations

import pytest

from cch2newapi.app_config import AppConfig, load_app_config


def test_load_app_config_defaults_when_missing(tmp_path) -> None:
    config = load_app_config(tmp_path / "missing.yaml")

    assert isinstance(config, AppConfig)
    assert config.web.port == 8000
    assert config.testing.match_models == ["gpt-5.2"]
    assert config.testing.max_concurrency == 20
    assert config.testing.skip_recent_minutes == 0


def test_load_app_config_from_yaml(tmp_path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "\n".join(
            [
                "web:",
                "  title: Demo",
                "  port: 9000",
                "testing:",
                "  match_models:",
                "    - gpt-5.4",
                "  max_concurrency: 8",
                "  skip_recent_minutes: 30",
                "paths:",
                "  log_path: logs/demo.log",
            ]
        ),
        encoding="utf-8",
    )

    config = load_app_config(config_path)

    assert config.web.title == "Demo"
    assert config.web.port == 9000
    assert config.testing.match_models == ["gpt-5.4"]
    assert config.testing.max_concurrency == 8
    assert config.testing.skip_recent_minutes == 30
    assert config.paths.log_path == "logs/demo.log"


def test_load_app_config_rejects_non_mapping(tmp_path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text("- just\n- a\n- list\n", encoding="utf-8")

    with pytest.raises(ValueError):
        load_app_config(config_path)
