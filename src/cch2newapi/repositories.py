"""Source extract and target load repositories."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import Any, Protocol

from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine

from .models import ChannelMutation, ChannelPayload, ChannelRecord, ProviderRecord, UpsertResult

LOG = logging.getLogger(__name__)
_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9_.]+$")


def _validate_identifier(identifier: str, *, field_name: str) -> str:
    if not _SAFE_IDENTIFIER.match(identifier):
        raise ValueError(f"Unsafe SQL identifier for {field_name}: {identifier!r}")
    return identifier


def _normalize_base_url_for_dedupe(value: str) -> str:
    return value.rstrip("/") or value


def _to_provider_record(row: dict[str, Any]) -> ProviderRecord:
    return ProviderRecord(
        id=row["id"],
        name=row["name"],
        description=row.get("description"),
        url=row["url"],
        key=row["key"],
        is_enabled=row["is_enabled"],
        weight=row["weight"] or 0,
        priority=row["priority"] or 0,
        group_tag=row.get("group_tag"),
        provider_type=row["provider_type"],
        model_redirects=row.get("model_redirects"),
        allowed_models=row.get("allowed_models"),
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
        deleted_at=row.get("deleted_at"),
        provider_vendor_id=row.get("provider_vendor_id"),
        cost_multiplier=row.get("cost_multiplier"),
        limit_5h_usd=row.get("limit_5h_usd"),
        limit_daily_usd=row.get("limit_daily_usd"),
        limit_weekly_usd=row.get("limit_weekly_usd"),
        limit_monthly_usd=row.get("limit_monthly_usd"),
        limit_total_usd=row.get("limit_total_usd"),
        limit_concurrent_sessions=row.get("limit_concurrent_sessions"),
        tpm=row.get("tpm"),
        rpm=row.get("rpm"),
        rpd=row.get("rpd"),
        cc=row.get("cc"),
        circuit_breaker_failure_threshold=row.get("circuit_breaker_failure_threshold"),
        circuit_breaker_open_duration=row.get("circuit_breaker_open_duration"),
        circuit_breaker_half_open_success_threshold=row.get("circuit_breaker_half_open_success_threshold"),
        proxy_url=row.get("proxy_url"),
        proxy_fallback_to_direct=row.get("proxy_fallback_to_direct"),
        codex_instructions_strategy=row.get("codex_instructions_strategy"),
        website_url=row.get("website_url"),
        favicon_url=row.get("favicon_url"),
        first_byte_timeout_streaming_ms=row.get("first_byte_timeout_streaming_ms"),
        streaming_idle_timeout_ms=row.get("streaming_idle_timeout_ms"),
        request_timeout_non_streaming_ms=row.get("request_timeout_non_streaming_ms"),
        mcp_passthrough_type=row.get("mcp_passthrough_type"),
        mcp_passthrough_url=row.get("mcp_passthrough_url"),
        daily_reset_mode=row.get("daily_reset_mode"),
        daily_reset_time=row.get("daily_reset_time"),
        max_retry_attempts=row.get("max_retry_attempts"),
        cache_ttl_preference=row.get("cache_ttl_preference"),
        preserve_client_ip=row.get("preserve_client_ip"),
        context_1m_preference=row.get("context_1m_preference"),
        total_cost_reset_at=row.get("total_cost_reset_at"),
        codex_reasoning_effort_preference=row.get("codex_reasoning_effort_preference"),
        codex_reasoning_summary_preference=row.get("codex_reasoning_summary_preference"),
        codex_text_verbosity_preference=row.get("codex_text_verbosity_preference"),
        codex_parallel_tool_calls_preference=row.get("codex_parallel_tool_calls_preference"),
        anthropic_max_tokens_preference=row.get("anthropic_max_tokens_preference"),
        anthropic_thinking_budget_preference=row.get("anthropic_thinking_budget_preference"),
        gemini_google_search_preference=row.get("gemini_google_search_preference"),
        group_priorities=row.get("group_priorities"),
        anthropic_adaptive_thinking=row.get("anthropic_adaptive_thinking"),
        swap_cache_ttl_billing=row.get("swap_cache_ttl_billing"),
        allowed_clients=row.get("allowed_clients"),
        blocked_clients=row.get("blocked_clients"),
        active_time_start=row.get("active_time_start"),
        active_time_end=row.get("active_time_end"),
        codex_service_tier_preference=row.get("codex_service_tier_preference"),
    )


def _to_channel_record(row: dict[str, Any]) -> ChannelRecord:
    return ChannelRecord(
        id=row["id"],
        channel_type=row["channel_type"],
        key=row["key"],
        status=row["status"],
        name=row.get("name"),
        weight=row.get("weight") or 0,
        created_time=row.get("created_time"),
        base_url=row["base_url"],
        models=row.get("models"),
        group_name=row.get("group_name") or "",
        model_mapping=row.get("model_mapping"),
        priority=row.get("priority") or 0,
        tag=row.get("tag") or "",
        remark=row.get("remark"),
        channel_info=row.get("channel_info"),
        settings=row.get("settings"),
        test_model=row.get("test_model"),
        auto_ban=row.get("auto_ban") or 0,
        other_info=row.get("other_info"),
        open_ai_organization=row.get("open_ai_organization"),
        test_time=row.get("test_time"),
        response_time=row.get("response_time"),
        other=row.get("other"),
        balance=row.get("balance"),
        balance_updated_time=row.get("balance_updated_time"),
        used_quota=row.get("used_quota"),
        status_code_mapping=row.get("status_code_mapping"),
        setting=row.get("setting"),
        param_override=row.get("param_override"),
        header_override=row.get("header_override"),
    )


class ProviderRepository(Protocol):
    """Provider source reader abstraction."""

    def iter_providers(self, *, batch_size: int, since: datetime | None) -> Iterator[list[ProviderRecord]]:
        """Yield provider rows in batches."""


class ChannelRepository(Protocol):
    """Target writer abstraction."""

    def upsert_batch(self, channels: Sequence[ChannelPayload]) -> UpsertResult:
        """Insert or update channels idempotently."""


class ChannelAdminRepository(Protocol):
    """Administrative channel operations used by the Web UI."""

    def list_channels(self) -> list[ChannelRecord]:
        """Return all channel rows required by the UI."""

    def update_channel(self, channel_id: int, mutation: ChannelMutation) -> None:
        """Update mutable channel fields."""

    def delete_channels_by_ids(self, channel_ids: Sequence[int]) -> int:
        """Delete channels matching the provided ids."""


class ProviderAdminRepository(Protocol):
    """Administrative CCH provider operations used by the Web UI."""

    def delete_providers_by_ids(self, provider_ids: Sequence[int]) -> int:
        """Delete providers matching the provided ids."""


class SQLProviderRepository:
    """PostgreSQL providers reader implementation."""

    def __init__(self, engine: Engine, *, source_table: str = "public.providers", include_deleted: bool = False):
        self._engine = engine
        self._source_table = _validate_identifier(source_table, field_name="source_table")
        self._include_deleted = include_deleted

    def iter_providers(self, *, batch_size: int, since: datetime | None) -> Iterator[list[ProviderRecord]]:
        where_clauses = []
        if since is not None:
            where_clauses.append("updated_at >= :since")
        if not self._include_deleted:
            where_clauses.append("deleted_at IS NULL")

        where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"
        query = text(
            f"""
            SELECT
                id,
                name,
                description,
                url,
                "key" AS key,
                is_enabled,
                weight,
                priority,
                group_tag,
                provider_type,
                model_redirects,
                allowed_models,
                created_at,
                updated_at,
                deleted_at,
                provider_vendor_id,
                cost_multiplier,
                limit_5h_usd,
                limit_daily_usd,
                limit_weekly_usd,
                limit_monthly_usd,
                limit_total_usd,
                limit_concurrent_sessions,
                tpm,
                rpm,
                rpd,
                cc,
                circuit_breaker_failure_threshold,
                circuit_breaker_open_duration,
                circuit_breaker_half_open_success_threshold,
                proxy_url,
                proxy_fallback_to_direct,
                codex_instructions_strategy,
                website_url,
                favicon_url,
                first_byte_timeout_streaming_ms,
                streaming_idle_timeout_ms,
                request_timeout_non_streaming_ms,
                mcp_passthrough_type,
                mcp_passthrough_url,
                daily_reset_mode,
                daily_reset_time,
                max_retry_attempts,
                cache_ttl_preference,
                preserve_client_ip,
                context_1m_preference,
                total_cost_reset_at,
                codex_reasoning_effort_preference,
                codex_reasoning_summary_preference,
                codex_text_verbosity_preference,
                codex_parallel_tool_calls_preference,
                anthropic_max_tokens_preference,
                anthropic_thinking_budget_preference,
                gemini_google_search_preference,
                group_priorities,
                anthropic_adaptive_thinking,
                swap_cache_ttl_billing,
                allowed_clients,
                blocked_clients,
                active_time_start,
                active_time_end,
                codex_service_tier_preference
            FROM {self._source_table}
            WHERE {where_sql}
            ORDER BY id
            LIMIT :limit OFFSET :offset
            """
        )
        base_params: dict[str, Any] = {"limit": batch_size}
        if since is not None:
            base_params["since"] = since

        offset = 0
        while True:
            with self._engine.connect() as connection:
                rows = (
                    connection.execute(
                        query,
                        {
                            **base_params,
                            "offset": offset,
                        },
                    )
                    .mappings()
                    .all()
                )

            if not rows:
                break

            batch = [_to_provider_record(dict(row)) for row in rows]
            yield batch

            if len(rows) < batch_size:
                break
            offset += batch_size


class SQLChannelRepository:
    """MySQL channels writer with application-level upsert by `tag`."""

    def __init__(self, engine: Engine, *, target_table: str = "channels"):
        self._engine = engine
        self._target_table = _validate_identifier(target_table, field_name="target_table")

        self._select_existing = text(f"SELECT id, tag FROM {self._target_table} WHERE tag IN :tags").bindparams(
            bindparam("tags", expanding=True)
        )
        self._select_existing_by_base_url = text(
            f"""
            SELECT
                id,
                tag,
                `base_url` AS base_url,
                `key` AS channel_key
            FROM {self._target_table}
            WHERE `base_url` IN :base_urls
            """
        ).bindparams(bindparam("base_urls", expanding=True))

        self._insert_sql = text(
            f"""
            INSERT INTO {self._target_table}
            (
                `type`,
                `key`,
                `open_ai_organization`,
                `test_model`,
                `status`,
                `name`,
                `weight`,
                `created_time`,
                `test_time`,
                `response_time`,
                `base_url`,
                `other`,
                `balance`,
                `balance_updated_time`,
                `models`,
                `group`,
                `used_quota`,
                `model_mapping`,
                `status_code_mapping`,
                `priority`,
                `auto_ban`,
                `other_info`,
                `tag`,
                `setting`,
                `param_override`,
                `header_override`,
                `remark`,
                `channel_info`,
                `settings`
            )
            VALUES
            (
                :channel_type,
                :key,
                :open_ai_organization,
                :test_model,
                :status,
                :name,
                :weight,
                :created_time,
                :test_time,
                :response_time,
                :base_url,
                :other,
                :balance,
                :balance_updated_time,
                :models,
                :group_name,
                :used_quota,
                :model_mapping,
                :status_code_mapping,
                :priority,
                :auto_ban,
                :other_info,
                :tag,
                :setting,
                :param_override,
                :header_override,
                :remark,
                :channel_info,
                :settings
            )
            """
        )

        self._update_sql = text(
            f"""
            UPDATE {self._target_table}
            SET
                `type` = :channel_type,
                `key` = :key,
                `open_ai_organization` = :open_ai_organization,
                `test_model` = :test_model,
                `status` = :status,
                `name` = :name,
                `weight` = :weight,
                `created_time` = :created_time,
                `test_time` = :test_time,
                `response_time` = :response_time,
                `base_url` = :base_url,
                `other` = :other,
                `balance` = :balance,
                `balance_updated_time` = :balance_updated_time,
                `models` = :models,
                `group` = :group_name,
                `used_quota` = :used_quota,
                `model_mapping` = :model_mapping,
                `status_code_mapping` = :status_code_mapping,
                `priority` = :priority,
                `auto_ban` = :auto_ban,
                `other_info` = :other_info,
                `remark` = :remark,
                `setting` = :setting,
                `param_override` = :param_override,
                `header_override` = :header_override,
                `channel_info` = :channel_info,
                `settings` = :settings
            WHERE id = :id
            """
        )

    @staticmethod
    def _to_params(channel: ChannelPayload) -> dict[str, Any]:
        return {
            "channel_type": channel.channel_type,
            "key": channel.key,
            "open_ai_organization": channel.open_ai_organization,
            "test_model": channel.test_model,
            "status": channel.status,
            "name": channel.name,
            "weight": channel.weight,
            "created_time": channel.created_time,
            "test_time": channel.test_time,
            "response_time": channel.response_time,
            "base_url": channel.base_url,
            "other": channel.other,
            "balance": channel.balance,
            "balance_updated_time": channel.balance_updated_time,
            "models": channel.models,
            "group_name": channel.group_name,
            "used_quota": channel.used_quota,
            "model_mapping": channel.model_mapping,
            "status_code_mapping": channel.status_code_mapping,
            "priority": channel.priority,
            "tag": channel.tag,
            "setting": channel.setting,
            "param_override": channel.param_override,
            "header_override": channel.header_override,
            "remark": channel.remark,
            "channel_info": channel.channel_info,
            "settings": channel.settings,
            "auto_ban": channel.auto_ban,
            "other_info": channel.other_info,
        }

    def upsert_batch(self, channels: Sequence[ChannelPayload]) -> UpsertResult:
        if not channels:
            return UpsertResult()

        result = UpsertResult()
        tags = [item.tag for item in channels]
        normalized_base_urls = {_normalize_base_url_for_dedupe(item.base_url) for item in channels}
        base_urls = list(normalized_base_urls | {f"{url}/" for url in normalized_base_urls if url})

        with self._engine.begin() as connection:
            existing_rows = connection.execute(self._select_existing, {"tags": tags}).mappings().all()
            existing_tag_to_id = {row["tag"]: row["id"] for row in existing_rows}
            existing_pair_rows = (
                connection.execute(self._select_existing_by_base_url, {"base_urls": base_urls}).mappings().all()
            )
            existing_pair_to_id = {
                (
                    _normalize_base_url_for_dedupe(str(row["base_url"])),
                    str(row["channel_key"]),
                ): row["id"]
                for row in existing_pair_rows
                if row.get("base_url") and row.get("channel_key")
            }
            seen_pairs = set(existing_pair_to_id.keys())

            for item in channels:
                params = self._to_params(item)
                try:
                    existing_id = existing_tag_to_id.get(item.tag)
                    if existing_id is None:
                        pair = (_normalize_base_url_for_dedupe(item.base_url), item.key)
                        if pair in seen_pairs:
                            result.skipped += 1
                            LOG.info("Skip duplicate channel by base_url+key: tag=%s", item.tag)
                            continue

                        connection.execute(self._insert_sql, params)
                        result.inserted += 1
                        seen_pairs.add(pair)
                    else:
                        connection.execute(self._update_sql, {**params, "id": existing_id})
                        result.updated += 1
                except Exception as exc:  # pragma: no cover - driven by DB errors
                    message = f"tag={item.tag}: {exc!s}"
                    LOG.exception("Failed to upsert channel")
                    result.failed += 1
                    result.errors.append(message)

        return result


class SQLChannelAdminRepository:
    """Administrative reader/writer for NewAPI channels."""

    def __init__(self, engine: Engine, *, target_table: str = "channels"):
        self._engine = engine
        self._target_table = _validate_identifier(target_table, field_name="target_table")
        self._list_sql = text(
            f"""
            SELECT
                id,
                `type` AS channel_type,
                `key` AS `key`,
                `open_ai_organization` AS open_ai_organization,
                `test_model` AS test_model,
                `status` AS status,
                `name` AS `name`,
                `weight` AS weight,
                `created_time` AS created_time,
                `test_time` AS test_time,
                `response_time` AS response_time,
                `base_url` AS base_url,
                `other` AS `other`,
                `balance` AS balance,
                `balance_updated_time` AS balance_updated_time,
                `models` AS models,
                `group` AS group_name,
                `used_quota` AS used_quota,
                `model_mapping` AS model_mapping,
                `status_code_mapping` AS status_code_mapping,
                `priority` AS priority,
                `auto_ban` AS auto_ban,
                `other_info` AS other_info,
                `tag` AS tag,
                `setting` AS setting,
                `param_override` AS param_override,
                `header_override` AS header_override,
                `remark` AS remark,
                `channel_info` AS channel_info,
                `settings` AS settings
            FROM {self._target_table}
            ORDER BY id
            """
        )
        self._delete_preview_sql = text(
            f"""
            SELECT
                id,
                `name` AS `name`,
                `tag` AS tag
            FROM {self._target_table}
            WHERE id IN :ids
            """
        ).bindparams(bindparam("ids", expanding=True))
        self._delete_sql = text(f"DELETE FROM {self._target_table} WHERE id IN :ids").bindparams(
            bindparam("ids", expanding=True)
        )

    def list_channels(self) -> list[ChannelRecord]:
        with self._engine.connect() as connection:
            rows = connection.execute(self._list_sql).mappings().all()
        return [_to_channel_record(dict(row)) for row in rows]

    def update_channel(self, channel_id: int, mutation: ChannelMutation) -> None:
        assignments: list[str] = []
        params: dict[str, Any] = {"id": channel_id}

        if mutation.status is not None:
            assignments.append("`status` = :status")
            params["status"] = mutation.status
        if mutation.tag is not None:
            assignments.append("`tag` = :tag")
            params["tag"] = mutation.tag
        if mutation.group_name is not None:
            assignments.append("`group` = :group_name")
            params["group_name"] = mutation.group_name
        if mutation.test_model is not None:
            assignments.append("`test_model` = :test_model")
            params["test_model"] = mutation.test_model
        if mutation.other_info is not None:
            assignments.append("`other_info` = :other_info")
            params["other_info"] = mutation.other_info
        if mutation.channel_info is not None:
            assignments.append("`channel_info` = :channel_info")
            params["channel_info"] = mutation.channel_info
        if mutation.settings is not None:
            assignments.append("`settings` = :settings")
            params["settings"] = mutation.settings
        if mutation.setting is not None:
            assignments.append("`setting` = :setting")
            params["setting"] = mutation.setting
        if mutation.param_override is not None:
            assignments.append("`param_override` = :param_override")
            params["param_override"] = mutation.param_override
        if mutation.header_override is not None:
            assignments.append("`header_override` = :header_override")
            params["header_override"] = mutation.header_override
        if mutation.status_code_mapping is not None:
            assignments.append("`status_code_mapping` = :status_code_mapping")
            params["status_code_mapping"] = mutation.status_code_mapping
        if mutation.other is not None:
            assignments.append("`other` = :other")
            params["other"] = mutation.other
        if mutation.test_time is not None:
            assignments.append("`test_time` = :test_time")
            params["test_time"] = mutation.test_time
        if mutation.response_time is not None:
            assignments.append("`response_time` = :response_time")
            params["response_time"] = mutation.response_time

        if not assignments:
            return

        statement = text(f"UPDATE {self._target_table} SET {', '.join(assignments)} WHERE id = :id")
        with self._engine.begin() as connection:
            connection.execute(statement, params)

    def delete_channels_by_ids(self, channel_ids: Sequence[int]) -> int:
        ids = [item for item in channel_ids if item > 0]
        if not ids:
            LOG.info("Delete NewAPI channels skipped: no channel ids provided")
            return 0

        with self._engine.begin() as connection:
            existing_rows = connection.execute(self._delete_preview_sql, {"ids": ids}).mappings().all()
            existing_ids = [int(row["id"]) for row in existing_rows]
            missing_ids = [item for item in ids if item not in set(existing_ids)]

            if not existing_rows:
                LOG.info("Delete NewAPI channels skipped: no matching channels found for ids=%s", ids)
                return 0

            descriptions = ", ".join(
                f'{row["id"]}:{row.get("name") or "-"} [{row.get("tag") or "-"}]'
                for row in existing_rows
            )
            LOG.info("Deleting NewAPI channels: %s", descriptions)

            result = connection.execute(self._delete_sql, {"ids": existing_ids})
            deleted = int(result.rowcount or 0)

        LOG.info("Deleted %s NewAPI channels", deleted)
        if missing_ids:
            LOG.warning("NewAPI channels not found for deletion: ids=%s", missing_ids)
        return deleted


class SQLProviderAdminRepository:
    """Administrative deleter for CCH providers."""

    def __init__(self, engine: Engine, *, source_table: str = "public.providers"):
        self._engine = engine
        self._source_table = _validate_identifier(source_table, field_name="source_table")
        self._delete_preview_sql = text(
            f"""
            SELECT
                id,
                name,
                group_tag
            FROM {self._source_table}
            WHERE id IN :ids
            """
        ).bindparams(bindparam("ids", expanding=True))
        self._delete_sql = text(f"DELETE FROM {self._source_table} WHERE id IN :ids").bindparams(
            bindparam("ids", expanding=True)
        )

    def delete_providers_by_ids(self, provider_ids: Sequence[int]) -> int:
        ids = [item for item in provider_ids if item > 0]
        if not ids:
            LOG.info("Delete CCH providers skipped: no provider ids provided")
            return 0

        with self._engine.begin() as connection:
            existing_rows = connection.execute(self._delete_preview_sql, {"ids": ids}).mappings().all()
            existing_ids = [int(row["id"]) for row in existing_rows]
            missing_ids = [item for item in ids if item not in set(existing_ids)]

            if not existing_rows:
                LOG.info("Delete CCH providers skipped: no matching providers found for ids=%s", ids)
                return 0

            descriptions = ", ".join(
                f'{row["id"]}:{row.get("name") or "-"} [group={row.get("group_tag") or "-"}]'
                for row in existing_rows
            )
            LOG.info("Deleting CCH providers: %s", descriptions)

            result = connection.execute(self._delete_sql, {"ids": existing_ids})
            deleted = int(result.rowcount or 0)

        LOG.info("Deleted %s CCH providers", deleted)
        if missing_ids:
            LOG.warning("CCH providers not found for deletion: ids=%s", missing_ids)
        return deleted


__all__ = [
    "ChannelAdminRepository",
    "ChannelRepository",
    "ProviderAdminRepository",
    "ProviderRepository",
    "SQLChannelAdminRepository",
    "SQLChannelRepository",
    "SQLProviderAdminRepository",
    "SQLProviderRepository",
]
