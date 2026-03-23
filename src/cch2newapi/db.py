"""Database engine and connectivity helpers."""

from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


def create_sqlalchemy_engine(dsn: str, *, pool_pre_ping: bool = True) -> Engine:
    """Create SQLAlchemy engine with conservative defaults."""
    return create_engine(
        dsn,
        pool_pre_ping=pool_pre_ping,
        future=True,
    )


def check_connection(engine: Engine) -> None:
    """Raise database exception when connection cannot execute a trivial query."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))


__all__ = ["check_connection", "create_sqlalchemy_engine"]
