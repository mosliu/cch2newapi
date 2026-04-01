"""Application service backing the control-center API and UI."""

from __future__ import annotations

import json
import logging
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .app_config import AppConfig
from .channel_testing import OpenAIChannelTester
from .config import CliOverrides, SyncSettings
from .db import create_sqlalchemy_engine
from .models import (
    ChannelHealthCheck,
    ChannelMutation,
    ChannelOperationResult,
    ChannelRecord,
    ChannelTestRunSummary,
    ChannelTestResult,
    SyncStats,
)
from .repositories import (
    ChannelAdminRepository,
    SQLChannelAdminRepository,
    SQLChannelRepository,
    SQLProviderAdminRepository,
    SQLProviderRepository,
)
from .service import SyncService
from .tagging import (
    build_tested_at_tag,
    contains_any_tag,
    find_sync_provider_id,
    join_tokens,
    merge_groups,
    model_matches,
    remove_tested_at_tags,
    strip_health_tags,
    was_tested_recently,
)


SyncRunner = Callable[[SyncSettings], SyncStats]
LOG = logging.getLogger(__name__)


def _parse_json_object(value: str | None) -> dict[str, object]:
    """Parse JSON object text without raising for malformed legacy values."""
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {"raw": value}
    return parsed if isinstance(parsed, dict) else {"value": parsed}


def _best_response_time_ms(health_check: ChannelHealthCheck) -> int | None:
    """Pick the fastest successful attempt duration for persistence."""
    durations = [item.duration_ms for item in health_check.attempts if item.success and item.duration_ms is not None]
    if not durations:
        return None
    return min(durations)


def _mark_summary(summary: ChannelTestRunSummary, result: ChannelTestResult, *, dry_run: bool) -> None:
    """Update aggregate counters after one channel result is produced."""
    if result.passed:
        summary.passed += 1
    else:
        summary.failed += 1
    if not dry_run:
        summary.updated += 1


class ChannelControlService:
    """Coordinate sync, testing, and maintenance operations."""

    def __init__(
        self,
        *,
        settings: SyncSettings,
        app_config: AppConfig,
        sync_runner: SyncRunner,
        channel_repository: ChannelAdminRepository,
        provider_repository: SQLProviderAdminRepository,
        tester: OpenAIChannelTester,
    ):
        self._settings = settings
        self._app_config = app_config
        self._sync_runner = sync_runner
        self._channel_repository = channel_repository
        self._provider_repository = provider_repository
        self._tester = tester

    def run_sync(
        self,
        *,
        dry_run: bool | None = None,
        since: datetime | None = None,
        batch_size: int | None = None,
        include_deleted: bool | None = None,
    ) -> SyncStats:
        """Run the existing provider -> channel sync with optional overrides."""
        overrides = CliOverrides(
            dry_run=dry_run,
            since=since,
            batch_size=batch_size,
            include_deleted=include_deleted,
        )
        effective_settings = self._settings.with_overrides(overrides)
        return self._sync_runner(effective_settings)

    def list_channels(
        self,
        *,
        selected_tags: Sequence[str] | None = None,
        active_only: bool | None = None,
        match_models: Sequence[str] | None = None,
    ) -> list[ChannelRecord]:
        """List channels filtered in Python to keep SQL portable and simple."""
        rows = self._channel_repository.list_channels()

        filtered = [row for row in rows if contains_any_tag(row.tag, selected_tags)]
        if active_only is True:
            filtered = [row for row in filtered if row.status == self._settings.enabled_status]
        elif active_only is False:
            filtered = [row for row in filtered if row.status != self._settings.enabled_status]

        if match_models:
            filtered = [row for row in filtered if model_matches(row.models, match_models)]

        return filtered

    def channel_summary(self) -> dict[str, object]:
        """Compute top-level counts for the dashboard."""
        channels = self._channel_repository.list_channels()
        active_count = sum(1 for item in channels if item.status == self._settings.enabled_status)
        inactive_count = len(channels) - active_count
        tag_counts = self.list_tag_counts()
        return {
            "total_channels": len(channels),
            "active_channels": active_count,
            "inactive_channels": inactive_count,
            "top_tags": tag_counts[:10],
        }

    def list_tag_counts(self) -> list[dict[str, object]]:
        """Return tag usage counts sorted by frequency then tag name."""
        counter: Counter[str] = Counter()
        for channel in self._channel_repository.list_channels():
            base_tags = remove_tested_at_tags(
                channel.tag,
                prefix=self._app_config.testing.timestamp_tag_prefix,
            )
            for tag in strip_health_tags(join_tokens(base_tags), []):
                counter[tag] += 1

        return [
            {"tag": tag, "count": count}
            for tag, count in sorted(counter.items(), key=lambda item: (-item[1], item[0]))
        ]

    def run_channel_tests(
        self,
        *,
        selected_tags: Sequence[str] | None = None,
        active_only: bool = True,
        match_models: Sequence[str] | None = None,
        request_models: Sequence[str] | None = None,
        limit: int | None = None,
        max_concurrency: int | None = None,
        skip_recent_minutes: int | None = None,
        dry_run: bool = False,
    ) -> ChannelTestRunSummary:
        """Probe channels and persist health annotations when requested."""
        match_model_list = [item for item in (match_models or self._app_config.testing.match_models) if item]
        request_model_list = [item for item in (request_models or self._app_config.testing.request_models) if item]
        filtered = self.list_channels(
            selected_tags=selected_tags,
            active_only=active_only,
            match_models=match_model_list,
        )
        effective_skip_recent = (
            self._app_config.testing.skip_recent_minutes if skip_recent_minutes is None else skip_recent_minutes
        )
        now = datetime.now(tz=timezone.utc)
        eligible = [
            channel
            for channel in filtered
            if not was_tested_recently(
                channel.tag,
                skip_recent_minutes=effective_skip_recent,
                now=now,
                prefix=self._app_config.testing.timestamp_tag_prefix,
            )
        ]

        effective_limit = limit or self._app_config.testing.max_channels_per_run
        selected = eligible[:effective_limit]
        summary = ChannelTestRunSummary(
            dry_run=dry_run,
            matched=len(filtered),
            skipped_recent=len(filtered) - len(eligible),
            tested=len(selected),
        )

        if not selected:
            return summary

        effective_concurrency = max_concurrency or self._app_config.testing.max_concurrency
        worker_count = max(1, min(effective_concurrency, len(selected)))
        ordered_results: dict[int, ChannelTestResult] = {}
        indexed_channels = list(enumerate(selected))

        if worker_count == 1:
            for index, channel in indexed_channels:
                health_check = self._safe_test_channel(channel, request_models=request_model_list)
                result = self._apply_health_check(
                    channel,
                    health_check=health_check,
                    request_models=request_model_list,
                    dry_run=dry_run,
                )
                ordered_results[index] = result
                _mark_summary(summary, result, dry_run=dry_run)
            summary.results = [ordered_results[index] for index, _ in indexed_channels]
            return summary

        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            future_map = {
                executor.submit(self._safe_test_channel, channel, request_models=request_model_list): (index, channel)
                for index, channel in indexed_channels
            }
            for future in as_completed(future_map):
                index, channel = future_map[future]
                health_check = future.result()
                result = self._apply_health_check(
                    channel,
                    health_check=health_check,
                    request_models=request_model_list,
                    dry_run=dry_run,
                )
                ordered_results[index] = result
                _mark_summary(summary, result, dry_run=dry_run)

        summary.results = [ordered_results[index] for index, _ in indexed_channels]
        return summary

    def add_group_by_tags(self, *, selected_tags: Sequence[str], group_name: str, dry_run: bool = False) -> ChannelOperationResult:
        """Merge the requested group into all channels matching any selected tag."""
        channels = self.list_channels(selected_tags=selected_tags)
        updated = 0
        for channel in channels:
            next_group = merge_groups(channel.group_name, group_name)
            if next_group == channel.group_name:
                continue
            if not dry_run:
                self._channel_repository.update_channel(channel.id, ChannelMutation(group_name=next_group))
            updated += 1

        return ChannelOperationResult(matched=len(channels), updated=updated, dry_run=dry_run)

    def delete_by_tags(
        self,
        *,
        selected_tags: Sequence[str],
        delete_newapi: bool,
        delete_cch: bool,
        dry_run: bool = False,
    ) -> ChannelOperationResult:
        """Delete matched channels and/or their source providers."""
        channels = self.list_channels(selected_tags=selected_tags)
        channel_ids = [item.id for item in channels]
        channels_without_sync_provider = [item for item in channels if find_sync_provider_id(item.tag) is None]
        provider_ids = sorted(
            {
                provider_id
                for item in channels
                if (provider_id := find_sync_provider_id(item.tag)) is not None
            }
        )

        if channels:
            channel_descriptions = ", ".join(
                f"{item.id}:{item.name or '-'} [{item.tag or '-'}]"
                for item in channels
            )
            LOG.info(
                "Delete-by-tag matched %s channels for tags=%s: %s",
                len(channels),
                list(selected_tags),
                channel_descriptions,
            )
        else:
            LOG.info("Delete-by-tag matched no channels for tags=%s", list(selected_tags))

        if channels_without_sync_provider and delete_cch:
            unresolved_descriptions = ", ".join(
                f"{item.id}:{item.name or '-'} [{item.tag or '-'}]"
                for item in channels_without_sync_provider
            )
            LOG.warning(
                "Matched channels without sync provider tag; CCH delete cannot resolve provider ids: %s",
                unresolved_descriptions,
            )

        result = ChannelOperationResult(matched=len(channels), dry_run=dry_run)
        if dry_run:
            LOG.info(
                "Delete-by-tag dry-run newapi=%s cch=%s channels=%s providers=%s",
                delete_newapi,
                delete_cch,
                len(channel_ids) if delete_newapi else 0,
                len(provider_ids) if delete_cch else 0,
            )
            result.deleted_channels = len(channel_ids) if delete_newapi else 0
            result.deleted_providers = len(provider_ids) if delete_cch else 0
            return result

        if delete_newapi:
            result.deleted_channels = self._channel_repository.delete_channels_by_ids(channel_ids)
        if delete_cch:
            result.deleted_providers = self._provider_repository.delete_providers_by_ids(provider_ids)

        LOG.info(
            "Delete-by-tag completed newapi=%s/%s cch=%s/%s for tags=%s",
            result.deleted_channels,
            len(channel_ids) if delete_newapi else 0,
            result.deleted_providers,
            len(provider_ids) if delete_cch else 0,
            list(selected_tags),
        )
        return result

    def read_recent_logs(self, *, line_count: int = 200) -> list[str]:
        """Return the tail of the application log file."""
        log_path = Path(self._app_config.paths.log_path)
        if not log_path.exists():
            return []

        lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        return lines[-line_count:]

    def read_document(self, name: str) -> dict[str, str]:
        """Read user-facing supporting documents exposed to the UI."""
        path_map = {
            "prd": Path("docs/prd.md"),
            "plan": Path(self._app_config.paths.plan_path),
            "questions": Path(self._app_config.paths.question_log_path),
        }
        if name not in path_map:
            raise KeyError(name)

        target = path_map[name]
        content = target.read_text(encoding="utf-8") if target.exists() else ""
        return {"name": name, "path": str(target), "content": content}

    def _apply_health_check(
        self,
        channel: ChannelRecord,
        *,
        health_check: ChannelHealthCheck,
        request_models: Sequence[str],
        dry_run: bool,
    ) -> ChannelTestResult:
        """Convert a probe result into persisted channel state."""
        health_tags = [
            self._app_config.testing.health_tags.unavailable,
            self._app_config.testing.health_tags.stream_only,
            self._app_config.testing.health_tags.response_only,
        ]
        base_tags = remove_tested_at_tags(
            channel.tag,
            prefix=self._app_config.testing.timestamp_tag_prefix,
        )
        next_tags = strip_health_tags(join_tokens(base_tags), health_tags)
        next_status = channel.status
        tested_at_dt = datetime.now(tz=timezone.utc)
        tested_at = int(tested_at_dt.timestamp())
        response_time = _best_response_time_ms(health_check)
        tested_tag = build_tested_at_tag(
            tested_at,
            prefix=self._app_config.testing.timestamp_tag_prefix,
        )

        if health_check.passed:
            next_tags.append("200")
            if health_check.stream_only:
                next_tags.append(self._app_config.testing.health_tags.stream_only)
            if health_check.response_only:
                next_tags.append(self._app_config.testing.health_tags.response_only)
        elif not health_check.inconclusive:
            next_status = self._settings.disabled_status
            next_tags.append(self._app_config.testing.health_tags.unavailable)
            next_tags.extend(str(code) for code in health_check.status_codes)

        next_tags.append(tested_tag)
        next_tags_value = join_tokens(next_tags)
        payload = {
            "tested_at": tested_at_dt.isoformat(),
            "request_models": list(request_models),
            "health": asdict(health_check),
        }
        merged_other_info = _parse_json_object(channel.other_info)
        merged_other_info["health_check"] = payload

        if not dry_run:
            self._channel_repository.update_channel(
                channel.id,
                ChannelMutation(
                    status=next_status,
                    tag=next_tags_value,
                    test_model=request_models[0] if request_models else channel.test_model,
                    other_info=json.dumps(merged_other_info, ensure_ascii=False),
                    test_time=tested_at,
                    response_time=response_time,
                ),
            )

        return ChannelTestResult(
            channel_id=channel.id,
            channel_name=channel.name,
            base_url=channel.base_url,
            passed=health_check.passed,
            status_after=next_status,
            tags_after=next_tags_value.split(",") if next_tags_value else [],
            group_after=channel.group_name,
            test_time=tested_at,
            response_time=response_time,
            status_codes=health_check.status_codes,
            notes=health_check.notes,
            attempts=health_check.attempts,
        )

    def _safe_test_channel(self, channel: ChannelRecord, *, request_models: Sequence[str]) -> ChannelHealthCheck:
        """Run the tester and degrade to a failed health result on unexpected errors."""
        try:
            return self._tester.test_channel(channel, request_models=request_models)
        except Exception as exc:  # pragma: no cover - defensive
            return ChannelHealthCheck(
                passed=False,
                notes=[f"Unhandled tester error: {exc!s}"],
            )


def build_control_service(*, settings: SyncSettings, app_config: AppConfig) -> ChannelControlService:
    """Build the production service wiring using real SQLAlchemy engines."""
    source_engine = create_sqlalchemy_engine(settings.source_dsn)
    target_engine = create_sqlalchemy_engine(settings.target_dsn)

    def run_sync(effective_settings: SyncSettings) -> SyncStats:
        service = SyncService(
            provider_repository=SQLProviderRepository(
                source_engine,
                source_table=effective_settings.source_table,
                include_deleted=effective_settings.include_deleted,
            ),
            channel_repository=SQLChannelRepository(
                target_engine,
                target_table=effective_settings.target_table,
            ),
            settings=effective_settings,
        )
        return service.run(since=effective_settings.since, dry_run=effective_settings.dry_run)

    return ChannelControlService(
        settings=settings,
        app_config=app_config,
        sync_runner=run_sync,
        channel_repository=SQLChannelAdminRepository(
            target_engine,
            target_table=settings.target_table,
        ),
        provider_repository=SQLProviderAdminRepository(
            source_engine,
            source_table=settings.source_table,
        ),
        tester=OpenAIChannelTester(config=app_config.testing),
    )


__all__ = ["ChannelControlService", "build_control_service"]
