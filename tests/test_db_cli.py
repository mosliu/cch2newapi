from __future__ import annotations

import json
from types import SimpleNamespace

from sqlalchemy import create_engine
from typer.testing import CliRunner

from cch2newapi.cli import app, parse_since
from cch2newapi.config import SyncSettings
from cch2newapi.db import check_connection, create_sqlalchemy_engine
from cch2newapi.logging_utils import read_recent_logs
from cch2newapi.models import SyncStats


def test_create_sqlalchemy_engine() -> None:
    engine = create_sqlalchemy_engine("sqlite+pysqlite:///:memory:")
    assert engine is not None


def test_check_connection() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    check_connection(engine)


def test_parse_since() -> None:
    dt = parse_since("2026-03-20T08:00:00+08:00")
    assert dt is not None
    assert dt.year == 2026
    assert dt.month == 3
    assert dt.day == 20


def test_print_env_template_command() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["print-env-template"])

    assert result.exit_code == 0
    assert "CCH2NEWAPI_SOURCE_DSN" in result.output


def _settings() -> SyncSettings:
    return SyncSettings(
        source_dsn="postgresql+psycopg://u:p@localhost:5432/cch",
        target_dsn="mysql+pymysql://u:p@localhost:3306/newapi",
        batch_size=20,
        dry_run=True,
        include_deleted=True,
        provider_type_mapping={"claude": 9},
    )


def test_sync_command_success(monkeypatch) -> None:  # noqa: ANN001
    settings = _settings()
    captured = {"checks": [], "overrides": None}

    def fake_setup_logging(level: str) -> None:
        assert level == "DEBUG"

    def fake_load_settings(*, overrides):  # noqa: ANN001
        captured["overrides"] = overrides
        return settings

    def fake_create_engine(dsn: str):
        return SimpleNamespace(dsn=dsn)

    def fake_check_connection(engine) -> None:  # noqa: ANN001
        captured["checks"].append(engine.dsn)

    def fake_provider_repository(engine, **kwargs):  # noqa: ANN001
        return {"kind": "provider", "engine": engine, "kwargs": kwargs}

    def fake_channel_repository(engine, **kwargs):  # noqa: ANN001
        return {"kind": "channel", "engine": engine, "kwargs": kwargs}

    class FakeSyncService:
        def __init__(self, *, provider_repository, channel_repository, settings):  # noqa: ANN001
            assert provider_repository["kind"] == "provider"
            assert channel_repository["kind"] == "channel"
            assert provider_repository["kwargs"]["source_table"] == settings.source_table
            assert channel_repository["kwargs"]["target_table"] == settings.target_table
            self._settings = settings

        def run(self, *, since, dry_run):  # noqa: ANN001
            assert since == self._settings.since
            assert dry_run is settings.dry_run
            return SyncStats(
                read=2,
                transformed=2,
                skipped=2,
                batches=1,
                dry_run=True,
            )

    monkeypatch.setattr("cch2newapi.cli.setup_logging", fake_setup_logging)
    monkeypatch.setattr("cch2newapi.cli.load_settings", fake_load_settings)
    monkeypatch.setattr("cch2newapi.cli.create_sqlalchemy_engine", fake_create_engine)
    monkeypatch.setattr("cch2newapi.cli.check_connection", fake_check_connection)
    monkeypatch.setattr("cch2newapi.cli.SQLProviderRepository", fake_provider_repository)
    monkeypatch.setattr("cch2newapi.cli.SQLChannelRepository", fake_channel_repository)
    monkeypatch.setattr("cch2newapi.cli.SyncService", FakeSyncService)
    monkeypatch.setattr("cch2newapi.cli.uuid.uuid4", lambda: SimpleNamespace(hex="deadbeefcafebabe"))

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "sync",
            "--source-dsn",
            settings.source_dsn,
            "--target-dsn",
            settings.target_dsn,
            "--batch-size",
            "20",
            "--dry-run",
            "--include-deleted",
            "--log-level",
            "DEBUG",
        ],
    )

    assert result.exit_code == 0
    assert captured["checks"] == [settings.source_dsn, settings.target_dsn]
    assert captured["overrides"].batch_size == 20
    assert captured["overrides"].dry_run is True
    assert captured["overrides"].include_deleted is True

    output = json.loads(result.output)
    assert output["run_id"] == "deadbeefcafe"
    assert output["dry_run"] is True
    assert output["read"] == 2
    assert output["failed"] == 0


def test_sync_command_invalid_configuration(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr("cch2newapi.cli.setup_logging", lambda level: None)
    monkeypatch.setattr("cch2newapi.cli.load_settings", lambda *, overrides: (_ for _ in ()).throw(ValueError("bad")))

    runner = CliRunner()
    result = runner.invoke(app, ["sync"])

    assert result.exit_code == 2
    assert "[ERROR] Invalid configuration: bad" in result.output


def test_sync_command_connectivity_failure(monkeypatch) -> None:  # noqa: ANN001
    settings = _settings()

    monkeypatch.setattr("cch2newapi.cli.setup_logging", lambda level: None)
    monkeypatch.setattr("cch2newapi.cli.load_settings", lambda *, overrides: settings)
    monkeypatch.setattr("cch2newapi.cli.create_sqlalchemy_engine", lambda dsn: SimpleNamespace(dsn=dsn))
    monkeypatch.setattr(
        "cch2newapi.cli.check_connection",
        lambda engine: (_ for _ in ()).throw(RuntimeError(f"cannot connect to {engine.dsn}")),
    )

    runner = CliRunner()
    result = runner.invoke(app, ["sync"])

    assert result.exit_code == 3
    assert "[ERROR] Database connectivity check failed: cannot connect to" in result.output


def test_sync_command_returns_nonzero_when_service_reports_errors(monkeypatch) -> None:  # noqa: ANN001
    settings = _settings()

    monkeypatch.setattr("cch2newapi.cli.setup_logging", lambda level: None)
    monkeypatch.setattr("cch2newapi.cli.load_settings", lambda *, overrides: settings)
    monkeypatch.setattr("cch2newapi.cli.create_sqlalchemy_engine", lambda dsn: SimpleNamespace(dsn=dsn))
    monkeypatch.setattr("cch2newapi.cli.check_connection", lambda engine: None)
    monkeypatch.setattr(
        "cch2newapi.cli.SQLProviderRepository",
        lambda engine, **kwargs: {"kind": "provider", "engine": engine, "kwargs": kwargs},
    )
    monkeypatch.setattr(
        "cch2newapi.cli.SQLChannelRepository",
        lambda engine, **kwargs: {"kind": "channel", "engine": engine, "kwargs": kwargs},
    )

    class FakeSyncService:
        def __init__(self, *, provider_repository, channel_repository, settings):  # noqa: ANN001
            self._settings = settings

        def run(self, *, since, dry_run):  # noqa: ANN001
            return SyncStats(
                read=1,
                transformed=1,
                failed=1,
                batches=1,
                dry_run=False,
                errors=["tag=cch_provider_1: boom"],
            )

    monkeypatch.setattr("cch2newapi.cli.SyncService", FakeSyncService)

    runner = CliRunner()
    result = runner.invoke(app, ["sync"])

    assert result.exit_code == 1
    output = json.loads(result.output)
    assert output["failed"] == 1
    assert output["errors"] == ["tag=cch_provider_1: boom"]


def test_serve_command_uses_app_config_defaults(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(
        "cch2newapi.cli.load_app_config",
        lambda: SimpleNamespace(
            web=SimpleNamespace(host="127.0.0.1", port=8123),
            paths=SimpleNamespace(log_path="logs/test.log"),
        ),
    )
    monkeypatch.setattr("cch2newapi.cli.setup_logging", lambda level, log_path=None: None)
    monkeypatch.setattr("cch2newapi.cli.load_settings", lambda: "fake-settings")
    monkeypatch.setattr("cch2newapi.cli.create_app", lambda settings=None, app_config=None: "fake-app")

    called = {}

    def fake_run(app, host, port, reload, log_level):  # noqa: ANN001
        called.update({"app": app, "host": host, "port": port, "reload": reload, "log_level": log_level})

    monkeypatch.setattr("cch2newapi.cli.uvicorn.run", fake_run)

    runner = CliRunner()
    result = runner.invoke(app, ["serve", "--no-reload", "--log-level", "WARNING"])

    assert result.exit_code == 0
    assert called == {
        "app": "fake-app",
        "host": "127.0.0.1",
        "port": 8123,
        "reload": False,
        "log_level": "warning",
    }


def test_serve_command_rejects_invalid_settings(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(
        "cch2newapi.cli.load_app_config",
        lambda: SimpleNamespace(
            web=SimpleNamespace(host="127.0.0.1", port=8123),
            paths=SimpleNamespace(log_path="logs/test.log"),
        ),
    )
    monkeypatch.setattr("cch2newapi.cli.setup_logging", lambda level, log_path=None: None)
    monkeypatch.setattr("cch2newapi.cli.load_settings", lambda: (_ for _ in ()).throw(ValueError("missing dsn")))

    runner = CliRunner()
    result = runner.invoke(app, ["serve"])

    assert result.exit_code == 2
    assert "[ERROR] Invalid configuration: missing dsn" in result.output


def test_read_recent_logs(tmp_path) -> None:
    log_path = tmp_path / "app.log"
    log_path.write_text("one\ntwo\nthree\n", encoding="utf-8")

    assert read_recent_logs(str(log_path), line_count=2) == ["two", "three"]
    assert read_recent_logs(str(tmp_path / "missing.log"), line_count=2) == []
