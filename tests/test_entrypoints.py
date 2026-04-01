from __future__ import annotations

import logging
import runpy

import cch2newapi
from cch2newapi import cli as cli_module
from cch2newapi.logging_utils import setup_logging


def test_setup_logging() -> None:
    setup_logging("DEBUG")
    assert logging.getLogger().level in (logging.DEBUG, logging.NOTSET)


def test_package_main_aliases_cli_main() -> None:
    assert cch2newapi.main is cli_module.main


def test_cli_main_calls_app(monkeypatch) -> None:  # noqa: ANN001
    called = {"count": 0}

    class DummyApp:
        def __call__(self) -> None:
            called["count"] += 1

    monkeypatch.setattr(cli_module, "app", DummyApp())
    cli_module.main()

    assert called["count"] == 1


def test_module_entrypoint_calls_cli_main(monkeypatch) -> None:  # noqa: ANN001
    called = {"count": 0}

    def fake_main() -> None:
        called["count"] += 1

    monkeypatch.setattr(cli_module, "main", fake_main)

    runpy.run_module("cch2newapi.__main__", run_name="__main__")

    assert called["count"] == 1
