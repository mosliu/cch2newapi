from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine

from cch2newapi.config import SyncSettings
from cch2newapi.db import create_sqlalchemy_engine
from cch2newapi.repositories import SQLChannelRepository, SQLProviderRepository
from cch2newapi.service import SyncService

pytestmark = pytest.mark.integration


@dataclass(frozen=True, slots=True)
class LiveDatabaseFixture:
    source_dsn: str
    target_dsn: str
    source_engine: Engine
    target_engine: Engine
    source_table: str
    source_table_name: str
    target_table: str


def _integration_config_or_skip() -> tuple[str, str]:
    if os.getenv("CCH2NEWAPI_RUN_INTEGRATION_TESTS") != "1":
        pytest.skip("set CCH2NEWAPI_RUN_INTEGRATION_TESTS=1 to enable live integration tests")

    source_dsn = os.getenv("CCH2NEWAPI_TEST_SOURCE_DSN")
    target_dsn = os.getenv("CCH2NEWAPI_TEST_TARGET_DSN")
    if not source_dsn or not target_dsn:
        pytest.skip("set CCH2NEWAPI_TEST_SOURCE_DSN and CCH2NEWAPI_TEST_TARGET_DSN for live integration tests")

    return source_dsn, target_dsn


@pytest.fixture
def live_databases() -> Iterator[LiveDatabaseFixture]:
    source_dsn, target_dsn = _integration_config_or_skip()
    source_engine = create_sqlalchemy_engine(source_dsn)
    target_engine = create_sqlalchemy_engine(target_dsn)
    suffix = uuid.uuid4().hex[:8]
    source_table_name = f"providers_it_{suffix}"
    target_table = f"channels_it_{suffix}"

    _create_source_table(source_engine, source_table_name)
    _create_target_table(target_engine, target_table)

    try:
        yield LiveDatabaseFixture(
            source_dsn=source_dsn,
            target_dsn=target_dsn,
            source_engine=source_engine,
            target_engine=target_engine,
            source_table=f"public.{source_table_name}",
            source_table_name=source_table_name,
            target_table=target_table,
        )
    finally:
        _drop_target_table(target_engine, target_table)
        _drop_source_table(source_engine, source_table_name)
        source_engine.dispose()
        target_engine.dispose()


def _create_source_table(engine: Engine, table_name: str) -> None:
    ddl = f"""
    CREATE TABLE public.{table_name} (
        id BIGINT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT NULL,
        url TEXT NOT NULL,
        "key" TEXT NOT NULL,
        is_enabled BOOLEAN NOT NULL,
        weight INTEGER NULL,
        priority INTEGER NULL,
        group_tag TEXT NULL,
        provider_type TEXT NOT NULL,
        model_redirects JSONB NULL,
        allowed_models JSONB NULL,
        created_at TIMESTAMPTZ NULL,
        updated_at TIMESTAMPTZ NULL,
        deleted_at TIMESTAMPTZ NULL,
        provider_vendor_id BIGINT NULL,
        cost_multiplier NUMERIC(10, 4) NULL,
        limit_5h_usd NUMERIC(10, 4) NULL,
        limit_daily_usd NUMERIC(10, 4) NULL,
        limit_weekly_usd NUMERIC(10, 4) NULL,
        limit_monthly_usd NUMERIC(10, 4) NULL,
        limit_total_usd NUMERIC(10, 4) NULL
    )
    """
    with engine.begin() as connection:
        connection.execute(text(ddl))


def _drop_source_table(engine: Engine, table_name: str) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"DROP TABLE IF EXISTS public.{table_name}"))


def _create_target_table(engine: Engine, table_name: str) -> None:
    ddl = f"""
    CREATE TABLE `{table_name}` (
        id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `type` INT NOT NULL,
        `key` VARCHAR(255) NOT NULL,
        `status` INT NOT NULL,
        `name` VARCHAR(191) NULL,
        `weight` INT NOT NULL DEFAULT 0,
        `created_time` BIGINT NULL,
        `base_url` VARCHAR(191) NOT NULL,
        `models` TEXT NULL,
        `group` VARCHAR(64) NOT NULL,
        `model_mapping` JSON NULL,
        `priority` INT NOT NULL DEFAULT 0,
        `tag` VARCHAR(255) NOT NULL,
        `remark` VARCHAR(255) NULL,
        `channel_info` JSON NULL,
        `settings` JSON NULL,
        `test_model` VARCHAR(255) NULL,
        `auto_ban` TINYINT NOT NULL DEFAULT 1,
        `other_info` JSON NULL
    )
    """
    with engine.begin() as connection:
        connection.execute(text(ddl))


def _drop_target_table(engine: Engine, table_name: str) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"DROP TABLE IF EXISTS `{table_name}`"))


def _insert_provider(
    engine: Engine,
    table_name: str,
    *,
    provider_id: int,
    name: str,
    url: str,
    key: str,
    is_enabled: bool,
    weight: int,
    priority: int,
    group_tag: str,
    provider_type: str,
    allowed_models: object,
    model_redirects: object,
    created_at: datetime,
    updated_at: datetime,
) -> None:
    statement = text(
        f"""
        INSERT INTO public.{table_name}
        (
            id,
            name,
            description,
            url,
            "key",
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
        )
        VALUES
        (
            :id,
            :name,
            NULL,
            :url,
            :key,
            :is_enabled,
            :weight,
            :priority,
            :group_tag,
            :provider_type,
            CAST(:model_redirects AS JSONB),
            CAST(:allowed_models AS JSONB),
            :created_at,
            :updated_at,
            NULL,
            NULL,
            NULL,
            NULL,
            NULL,
            NULL,
            NULL,
            NULL
        )
        """
    )
    with engine.begin() as connection:
        connection.execute(
            statement,
            {
                "id": provider_id,
                "name": name,
                "url": url,
                "key": key,
                "is_enabled": is_enabled,
                "weight": weight,
                "priority": priority,
                "group_tag": group_tag,
                "provider_type": provider_type,
                "model_redirects": json.dumps(model_redirects),
                "allowed_models": json.dumps(allowed_models),
                "created_at": created_at,
                "updated_at": updated_at,
            },
        )


def _update_provider_name(engine: Engine, table_name: str, *, provider_id: int, name: str, updated_at: datetime) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(f'UPDATE public.{table_name} SET name = :name, updated_at = :updated_at WHERE id = :id'),
            {"id": provider_id, "name": name, "updated_at": updated_at},
        )


def _fetch_channels(engine: Engine, table_name: str) -> list[dict[str, object]]:
    with engine.connect() as connection:
        rows = (
            connection.execute(
                text(
                    f"""
                    SELECT
                        id,
                        `type` AS channel_type,
                        `name`,
                        `status`,
                        `base_url`,
                        `models`,
                        `group` AS group_name,
                        `priority`,
                        `tag`,
                        `test_model`,
                        CAST(`channel_info` AS CHAR) AS channel_info
                    FROM `{table_name}`
                    ORDER BY id
                    """
                )
            )
            .mappings()
            .all()
        )
    return [dict(row) for row in rows]


def test_sync_service_live_pg_to_mysql_round_trip(live_databases: LiveDatabaseFixture) -> None:
    created_at = datetime(2026, 3, 20, 1, 2, 3, tzinfo=timezone.utc)
    updated_at = datetime(2026, 3, 20, 4, 5, 6, tzinfo=timezone.utc)

    _insert_provider(
        live_databases.source_engine,
        live_databases.source_table_name,
        provider_id=1,
        name="provider-one",
        url="https://api.example.com/v1/",
        key="secret-1",
        is_enabled=True,
        weight=7,
        priority=10,
        group_tag="ops",
        provider_type="claude",
        allowed_models=["claude-3-5-sonnet", "gpt-4.1"],
        model_redirects={"claude-3-5-sonnet": "gpt-4.1"},
        created_at=created_at,
        updated_at=updated_at,
    )
    _insert_provider(
        live_databases.source_engine,
        live_databases.source_table_name,
        provider_id=2,
        name="provider-two",
        url="https://api.example.com/v2",
        key="secret-2",
        is_enabled=False,
        weight=3,
        priority=99,
        group_tag="ops",
        provider_type="claude",
        allowed_models=["gpt-5.2"],
        model_redirects={},
        created_at=created_at,
        updated_at=updated_at,
    )

    settings = SyncSettings(
        source_dsn=live_databases.source_dsn,
        target_dsn=live_databases.target_dsn,
        source_table=live_databases.source_table,
        target_table=live_databases.target_table,
        batch_size=10,
        provider_type_mapping={"claude": 9},
        default_group="fallback",
        default_test_model="gpt-5.2",
    )
    service = SyncService(
        provider_repository=SQLProviderRepository(
            live_databases.source_engine,
            source_table=live_databases.source_table,
        ),
        channel_repository=SQLChannelRepository(
            live_databases.target_engine,
            target_table=live_databases.target_table,
        ),
        settings=settings,
    )

    first_run = service.run()

    assert first_run.inserted == 2
    assert first_run.updated == 0
    assert first_run.failed == 0

    inserted_rows = _fetch_channels(live_databases.target_engine, live_databases.target_table)
    assert len(inserted_rows) == 2
    assert [row["tag"] for row in inserted_rows] == ["cch_provider_1", "cch_provider_2"]
    assert inserted_rows[0]["channel_type"] == 9
    assert inserted_rows[0]["base_url"] == "https://api.example.com/v1"
    assert inserted_rows[0]["models"] == "claude-3-5-sonnet,gpt-4.1"
    assert inserted_rows[0]["group_name"] == "ops"
    assert inserted_rows[0]["priority"] == 90
    assert inserted_rows[0]["test_model"] == "gpt-5.2"
    assert json.loads(str(inserted_rows[0]["channel_info"]))["provider_id"] == 1
    assert inserted_rows[1]["status"] == settings.disabled_status

    _update_provider_name(
        live_databases.source_engine,
        live_databases.source_table_name,
        provider_id=1,
        name="provider-one-updated",
        updated_at=datetime(2026, 3, 21, 0, 0, 0, tzinfo=timezone.utc),
    )

    second_run = service.run()

    assert second_run.inserted == 0
    assert second_run.updated == 2
    assert second_run.failed == 0

    updated_rows = _fetch_channels(live_databases.target_engine, live_databases.target_table)
    assert len(updated_rows) == 2
    assert updated_rows[0]["name"] == "provider-one-updated"
