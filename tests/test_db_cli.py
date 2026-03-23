from __future__ import annotations

from sqlalchemy import create_engine
from typer.testing import CliRunner

from cch2newapi.cli import app, parse_since
from cch2newapi.db import check_connection, create_sqlalchemy_engine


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
