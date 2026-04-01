"""FastAPI application exposing the control-center backend."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .admin_service import ChannelControlService, build_control_service
from .app_config import AppConfig, load_app_config
from .config import SyncSettings, load_settings


class SyncRunRequest(BaseModel):
    """Request body for running the provider sync from the UI."""

    dry_run: bool = True
    batch_size: int | None = Field(default=None, gt=0)
    since: datetime | None = None
    include_deleted: bool | None = None


class ChannelTestRequest(BaseModel):
    """Request body for channel health-check runs."""

    selected_tags: list[str] = Field(default_factory=list)
    match_models: list[str] = Field(default_factory=list)
    request_models: list[str] = Field(default_factory=list)
    active_only: bool = True
    limit: int | None = Field(default=None, gt=0)
    max_concurrency: int | None = Field(default=None, gt=0)
    skip_recent_minutes: int | None = Field(default=None, ge=0)
    dry_run: bool = False


class GroupOperationRequest(BaseModel):
    """Bulk group-update request."""

    selected_tags: list[str] = Field(default_factory=list)
    group_name: str
    dry_run: bool = False


class DeleteOperationRequest(BaseModel):
    """Bulk delete request."""

    selected_tags: list[str] = Field(default_factory=list)
    delete_newapi: bool = True
    delete_cch: bool = True
    dry_run: bool = True


def _serialize(value: Any) -> Any:
    """Convert dataclasses and other nested objects to JSON-friendly structures."""
    if is_dataclass(value):
        return asdict(value)
    return value


def create_app(
    *,
    settings: SyncSettings | None = None,
    app_config: AppConfig | None = None,
    service: ChannelControlService | None = None,
) -> FastAPI:
    """Create the FastAPI application and mount the Vue frontend."""
    effective_settings = settings or load_settings()
    effective_app_config = app_config or load_app_config()
    effective_service = service or build_control_service(settings=effective_settings, app_config=effective_app_config)

    app = FastAPI(title=effective_app_config.web.title)
    app.state.control_service = effective_service

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/config")
    def config() -> dict[str, object]:
        return effective_app_config.model_dump()

    @app.get("/api/summary")
    def summary() -> dict[str, object]:
        return effective_service.channel_summary()

    @app.get("/api/tags")
    def tags() -> list[dict[str, object]]:
        return effective_service.list_tag_counts()

    @app.get("/api/channels")
    def channels(
        tags: str | None = Query(default=None),
        models: str | None = Query(default=None),
        active_only: bool | None = Query(default=None),
    ) -> list[dict[str, object]]:
        selected_tags = [item.strip() for item in (tags or "").split(",") if item.strip()]
        selected_models = [item.strip() for item in (models or "").split(",") if item.strip()]
        rows = effective_service.list_channels(
            selected_tags=selected_tags,
            active_only=active_only,
            match_models=selected_models,
        )
        return [asdict(row) for row in rows]

    @app.post("/api/sync/run")
    def run_sync(request: SyncRunRequest) -> dict[str, object]:
        result = effective_service.run_sync(
            dry_run=request.dry_run,
            batch_size=request.batch_size,
            since=request.since,
            include_deleted=request.include_deleted,
        )
        return _serialize(result)

    @app.post("/api/tests/run")
    def run_channel_tests(request: ChannelTestRequest) -> dict[str, object]:
        result = effective_service.run_channel_tests(
            selected_tags=request.selected_tags,
            match_models=request.match_models,
            request_models=request.request_models,
            active_only=request.active_only,
            limit=request.limit,
            max_concurrency=request.max_concurrency,
            skip_recent_minutes=request.skip_recent_minutes,
            dry_run=request.dry_run,
        )
        return _serialize(result)

    @app.post("/api/channels/groups")
    def add_group(request: GroupOperationRequest) -> dict[str, object]:
        result = effective_service.add_group_by_tags(
            selected_tags=request.selected_tags,
            group_name=request.group_name,
            dry_run=request.dry_run,
        )
        return _serialize(result)

    @app.post("/api/channels/delete")
    def delete_by_tags(request: DeleteOperationRequest) -> dict[str, object]:
        result = effective_service.delete_by_tags(
            selected_tags=request.selected_tags,
            delete_newapi=request.delete_newapi,
            delete_cch=request.delete_cch,
            dry_run=request.dry_run,
        )
        return _serialize(result)

    @app.get("/api/logs")
    def logs(limit: int = Query(default=200, ge=1, le=1000)) -> dict[str, object]:
        return {"lines": effective_service.read_recent_logs(line_count=limit)}

    @app.get("/api/docs/{name}")
    def read_document(name: str) -> dict[str, str]:
        try:
            return effective_service.read_document(name)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"unknown doc: {name}") from exc

    web_root = Path(__file__).resolve().parent / "web"
    app.mount("/", StaticFiles(directory=web_root, html=True), name="web")
    return app


__all__ = ["create_app"]
