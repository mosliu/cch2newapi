"""Logging helpers."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from loguru import logger


class _InterceptHandler(logging.Handler):
    """Route standard-library logging records into loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        logger.opt(exception=record.exc_info, depth=6).log(level, record.getMessage())


def setup_logging(level: str = "INFO", *, log_path: str = "logs/cch2newapi.log") -> None:
    """Configure stderr and file sinks with loguru."""
    target_path = Path(log_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    logger.remove()
    logger.add(sys.stderr, level=level.upper(), enqueue=False)
    logger.add(
        target_path,
        level=level.upper(),
        rotation="5 MB",
        retention=5,
        encoding="utf-8",
        enqueue=False,
    )

    logging.basicConfig(handlers=[_InterceptHandler()], level=0, force=True)


def read_recent_logs(log_path: str = "logs/cch2newapi.log", *, line_count: int = 200) -> list[str]:
    """Read the tail of the main log file."""
    path = Path(log_path)
    if not path.exists():
        return []
    return path.read_text(encoding="utf-8", errors="ignore").splitlines()[-line_count:]


__all__ = ["read_recent_logs", "setup_logging"]
