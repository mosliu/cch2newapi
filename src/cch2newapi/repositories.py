"""Source extract and target load repositories."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import Any, Protocol

from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine

from .models import ChannelPayload, ProviderRecord, UpsertResult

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
    )


class ProviderRepository(Protocol):
    """Provider source reader abstraction."""

    def iter_providers(self, *, batch_size: int, since: datetime | None) -> Iterator[list[ProviderRecord]]:
        """Yield provider rows in batches."""


class ChannelRepository(Protocol):
    """Target writer abstraction."""

    def upsert_batch(self, channels: Sequence[ChannelPayload]) -> UpsertResult:
        """Insert or update channels idempotently."""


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
                limit_total_usd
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
                `status`,
                `name`,
                `weight`,
                `created_time`,
                `base_url`,
                `models`,
                `group`,
                `model_mapping`,
                `priority`,
                `tag`,
                `remark`,
                `channel_info`,
                `settings`,
                `test_model`,
                `auto_ban`,
                `other_info`
            )
            VALUES
            (
                :channel_type,
                :key,
                :status,
                :name,
                :weight,
                :created_time,
                :base_url,
                :models,
                :group_name,
                :model_mapping,
                :priority,
                :tag,
                :remark,
                :channel_info,
                :settings,
                :test_model,
                :auto_ban,
                :other_info
            )
            """
        )

        self._update_sql = text(
            f"""
            UPDATE {self._target_table}
            SET
                `type` = :channel_type,
                `key` = :key,
                `status` = :status,
                `name` = :name,
                `weight` = :weight,
                `created_time` = :created_time,
                `base_url` = :base_url,
                `models` = :models,
                `group` = :group_name,
                `model_mapping` = :model_mapping,
                `priority` = :priority,
                `remark` = :remark,
                `channel_info` = :channel_info,
                `settings` = :settings,
                `test_model` = :test_model,
                `auto_ban` = :auto_ban,
                `other_info` = :other_info
            WHERE id = :id
            """
        )

    @staticmethod
    def _to_params(channel: ChannelPayload) -> dict[str, Any]:
        return {
            "channel_type": channel.channel_type,
            "key": channel.key,
            "status": channel.status,
            "name": channel.name,
            "weight": channel.weight,
            "created_time": channel.created_time,
            "base_url": channel.base_url,
            "models": channel.models,
            "group_name": channel.group_name,
            "model_mapping": channel.model_mapping,
            "priority": channel.priority,
            "tag": channel.tag,
            "remark": channel.remark,
            "channel_info": channel.channel_info,
            "settings": channel.settings,
            "test_model": channel.test_model,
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


__all__ = [
    "ChannelRepository",
    "ProviderRepository",
    "SQLChannelRepository",
    "SQLProviderRepository",
]
