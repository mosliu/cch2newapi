"""Typer command-line interface."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime
from typing import Annotated

import typer
import uvicorn
from dateutil import parser as date_parser
from pydantic import ValidationError

from .api import create_app
from .app_config import load_app_config
from .config import CliOverrides, load_settings
from .db import check_connection, create_sqlalchemy_engine
from .logging_utils import setup_logging
from .repositories import SQLChannelRepository, SQLProviderRepository
from .service import SyncService

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Sync CCH PostgreSQL providers into NewAPI MySQL channels.",
)

LOG = logging.getLogger(__name__)


def parse_since(value: str | None) -> datetime | None:
    """Parse datetime string passed by CLI."""
    if value is None:
        return None
    return date_parser.isoparse(value)


def _print_summary(run_id: str, stats: dict[str, object]) -> None:
    typer.echo(json.dumps({"run_id": run_id, **stats}, ensure_ascii=False, indent=2))


@app.command()
def sync(
    source_dsn: Annotated[
        str | None,
        typer.Option("--source-dsn", help="PostgreSQL DSN for CCH source."),
    ] = None,
    target_dsn: Annotated[
        str | None,
        typer.Option("--target-dsn", help="MySQL DSN for NewAPI target."),
    ] = None,
    batch_size: Annotated[int | None, typer.Option("--batch-size", min=1)] = None,
    since: Annotated[
        str | None,
        typer.Option("--since", help="Only sync rows with updated_at >= since (ISO-8601)."),
    ] = None,
    dry_run: Annotated[
        bool | None,
        typer.Option("--dry-run/--no-dry-run", help="Dry-run: map only, skip database writes."),
    ] = None,
    include_deleted: Annotated[
        bool | None,
        typer.Option("--include-deleted/--exclude-deleted", help="Include soft-deleted providers."),
    ] = None,
    log_level: Annotated[str, typer.Option("--log-level")] = "INFO",
) -> None:
    """Execute provider -> channel synchronization."""

    run_id = uuid.uuid4().hex[:12]
    setup_logging(log_level)
    LOG.info("Start sync run_id=%s", run_id)

    try:
        overrides = CliOverrides(
            source_dsn=source_dsn,
            target_dsn=target_dsn,
            batch_size=batch_size,
            since=parse_since(since),
            dry_run=dry_run,
            include_deleted=include_deleted,
        )
        settings = load_settings(overrides=overrides)
    except (ValidationError, ValueError) as exc:
        typer.echo(f"[ERROR] Invalid configuration: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    source_engine = create_sqlalchemy_engine(settings.source_dsn)
    target_engine = create_sqlalchemy_engine(settings.target_dsn)

    try:
        check_connection(source_engine)
        check_connection(target_engine)
    except Exception as exc:
        typer.echo(f"[ERROR] Database connectivity check failed: {exc}", err=True)
        raise typer.Exit(code=3) from exc

    provider_repo = SQLProviderRepository(
        source_engine,
        source_table=settings.source_table,
        include_deleted=settings.include_deleted,
    )
    channel_repo = SQLChannelRepository(
        target_engine,
        target_table=settings.target_table,
    )
    service = SyncService(
        provider_repository=provider_repo,
        channel_repository=channel_repo,
        settings=settings,
    )

    stats = service.run(since=settings.since, dry_run=settings.dry_run)
    summary = {
        "dry_run": stats.dry_run,
        "batches": stats.batches,
        "read": stats.read,
        "transformed": stats.transformed,
        "inserted": stats.inserted,
        "updated": stats.updated,
        "skipped": stats.skipped,
        "failed": stats.failed,
        "errors": stats.errors,
    }
    _print_summary(run_id, summary)

    if stats.has_errors:
        raise typer.Exit(code=1)
    raise typer.Exit(code=0)


@app.command("print-env-template")
def print_env_template() -> None:
    """Print minimal environment template."""
    typer.echo(
        "\n".join(
            [
                "CCH2NEWAPI_SOURCE_DSN=postgresql+psycopg://cchuser:password@127.0.0.1:5432/cch",
                "CCH2NEWAPI_TARGET_DSN=mysql+pymysql://root:password@127.0.0.1:3306/newapi",
                "CCH2NEWAPI_BATCH_SIZE=200",
                "CCH2NEWAPI_INCLUDE_DELETED=false",
                "CCH2NEWAPI_DEFAULT_CHANNEL_TYPE=1",
                "CCH2NEWAPI_DEFAULT_MODELS=gpt-5.2,gpt-5.3-codex,gpt-5.4,gpt-5.1-codex,gpt-5.1,gpt-5.2-codex",
                "CCH2NEWAPI_DEFAULT_TEST_MODEL=gpt-5.2",
                "CCH2NEWAPI_PROVIDER_TYPE_MAPPING={\"claude\":1,\"gemini\":2,\"openai\":3}",
            ]
        )
    )


@app.command()
def serve(
    host: Annotated[str | None, typer.Option("--host", help="Bind host for the Web UI/API server.")] = None,
    port: Annotated[int | None, typer.Option("--port", min=1, max=65535)] = None,
    log_level: Annotated[str, typer.Option("--log-level")] = "INFO",
    reload: Annotated[bool, typer.Option("--reload/--no-reload")] = False,
) -> None:
    """Serve the FastAPI backend plus the Vue control-center frontend."""

    app_config = load_app_config()
    setup_logging(log_level, log_path=app_config.paths.log_path)
    try:
        settings = load_settings()
    except (ValidationError, ValueError) as exc:
        typer.echo(f"[ERROR] Invalid configuration: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    resolved_host = host or app_config.web.host
    resolved_port = port or app_config.web.port

    uvicorn.run(
        create_app(settings=settings, app_config=app_config),
        host=resolved_host,
        port=resolved_port,
        reload=reload,
        log_level=log_level.lower(),
    )


def main() -> None:
    """Script entrypoint."""
    app()


__all__ = ["app", "main", "parse_since"]
