from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

import pytest

from cch2newapi.models import ChannelPayload
from cch2newapi.repositories import SQLChannelRepository, SQLProviderRepository


@dataclass
class _FakeResult:
    rows: list[dict]

    def mappings(self) -> "_FakeResult":
        return self

    def all(self) -> list[dict]:
        return self.rows


class _FakeConnection:
    def __init__(self, responses: Iterator[_FakeResult]):
        self._responses = responses
        self.executed: list[tuple[object, dict]] = []

    def execute(self, statement, params=None):  # noqa: ANN001
        params = params or {}
        self.executed.append((statement, params))
        try:
            return next(self._responses)
        except StopIteration:
            return _FakeResult([])

    def __enter__(self) -> "_FakeConnection":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:  # noqa: ANN001
        return None


class _FakeEngine:
    def __init__(self, responses: list[_FakeResult]):
        self._responses = iter(responses)
        self.connections: list[_FakeConnection] = []

    @contextmanager
    def connect(self):
        conn = _FakeConnection(self._responses)
        self.connections.append(conn)
        yield conn

    @contextmanager
    def begin(self):
        conn = _FakeConnection(self._responses)
        self.connections.append(conn)
        yield conn


def test_provider_repository_iterates_batches() -> None:
    responses = [
        _FakeResult(
            [
                {
                    "id": 1,
                    "name": "n1",
                    "description": None,
                    "url": "u1",
                    "key": "k1",
                    "is_enabled": True,
                    "weight": 1,
                    "priority": 1,
                    "group_tag": "g",
                    "provider_type": "claude",
                    "model_redirects": None,
                    "allowed_models": None,
                    "created_at": None,
                    "updated_at": None,
                    "deleted_at": None,
                    "provider_vendor_id": None,
                    "cost_multiplier": None,
                    "limit_5h_usd": None,
                    "limit_daily_usd": None,
                    "limit_weekly_usd": None,
                    "limit_monthly_usd": None,
                    "limit_total_usd": None,
                }
            ]
        ),
        _FakeResult([]),
    ]
    engine = _FakeEngine(responses)
    repo = SQLProviderRepository(engine, source_table="public.providers")

    batches = list(repo.iter_providers(batch_size=100, since=None))

    assert len(batches) == 1
    assert batches[0][0].id == 1


def test_provider_repository_omits_since_param_when_none() -> None:
    responses = [_FakeResult([])]
    engine = _FakeEngine(responses)
    repo = SQLProviderRepository(engine, source_table="public.providers")

    batches = list(repo.iter_providers(batch_size=50, since=None))

    assert batches == []
    first_params = engine.connections[0].executed[0][1]
    assert "since" not in first_params
    assert first_params["limit"] == 50
    assert first_params["offset"] == 0


def test_provider_repository_includes_since_param_when_set() -> None:
    responses = [_FakeResult([])]
    engine = _FakeEngine(responses)
    repo = SQLProviderRepository(engine, source_table="public.providers")
    since = datetime(2026, 3, 20, 0, 0, tzinfo=timezone.utc)

    batches = list(repo.iter_providers(batch_size=50, since=since))

    assert batches == []
    first_params = engine.connections[0].executed[0][1]
    assert first_params["since"] == since
    assert first_params["limit"] == 50
    assert first_params["offset"] == 0


def test_provider_repository_rejects_unsafe_identifier() -> None:
    engine = _FakeEngine([])
    with pytest.raises(ValueError):
        SQLProviderRepository(engine, source_table="public.providers;DROP")


def test_channel_repository_insert_and_update_paths() -> None:
    # First query (by tags) says one tag exists and one is new.
    # Second query (by base_url) returns one existing pair for the update row.
    responses = [
        _FakeResult([{"id": 100, "tag": "cch_provider_1"}]),
        _FakeResult([{"id": 100, "tag": "cch_provider_1", "base_url": "u1/", "channel_key": "k1"}]),
        _FakeResult([]),
        _FakeResult([]),
    ]
    engine = _FakeEngine(responses)
    repo = SQLChannelRepository(engine, target_table="channels")

    batch = [
        ChannelPayload(
            channel_type=0,
            key="k1",
            status=1,
            name="p1",
            weight=1,
            created_time=1,
            base_url="u1",
            models=None,
            group_name="default",
            model_mapping=None,
            priority=0,
            tag="cch_provider_1",
            remark=None,
            channel_info=None,
            settings=None,
            test_model=None,
            auto_ban=1,
            other_info=None,
        ),
        ChannelPayload(
            channel_type=0,
            key="k2",
            status=1,
            name="p2",
            weight=1,
            created_time=1,
            base_url="u2",
            models=None,
            group_name="default",
            model_mapping=None,
            priority=0,
            tag="cch_provider_2",
            remark=None,
            channel_info=None,
            settings=None,
            test_model=None,
            auto_ban=1,
            other_info=None,
        ),
    ]
    result = repo.upsert_batch(batch)

    assert result.updated == 1
    assert result.inserted == 1
    assert ",\n            WHERE id = :id" not in str(repo._update_sql)


def test_channel_repository_skip_duplicate_by_base_url_and_key() -> None:
    responses = [
        _FakeResult([]),
        _FakeResult([{"id": 200, "tag": "existing", "base_url": "u1/", "channel_key": "k1"}]),
    ]
    engine = _FakeEngine(responses)
    repo = SQLChannelRepository(engine, target_table="channels")

    batch = [
        ChannelPayload(
            channel_type=0,
            key="k1",
            status=1,
            name="p1",
            weight=1,
            created_time=1,
            base_url="u1",
            models=None,
            group_name="default",
            model_mapping=None,
            priority=0,
            tag="cch_provider_99",
            remark=None,
            channel_info=None,
            settings=None,
            test_model=None,
            auto_ban=1,
            other_info=None,
        )
    ]

    result = repo.upsert_batch(batch)

    assert result.inserted == 0
    assert result.updated == 0
    assert result.skipped == 1


def test_channel_repository_skip_duplicate_inside_same_batch() -> None:
    responses = [
        _FakeResult([]),
        _FakeResult([]),
        _FakeResult([]),
    ]
    engine = _FakeEngine(responses)
    repo = SQLChannelRepository(engine, target_table="channels")

    batch = [
        ChannelPayload(
            channel_type=0,
            key="k1",
            status=1,
            name="p1",
            weight=1,
            created_time=1,
            base_url="u1",
            models=None,
            group_name="default",
            model_mapping=None,
            priority=0,
            tag="cch_provider_1",
            remark=None,
            channel_info=None,
            settings=None,
            test_model=None,
            auto_ban=1,
            other_info=None,
        ),
        ChannelPayload(
            channel_type=0,
            key="k1",
            status=1,
            name="p2",
            weight=1,
            created_time=1,
            base_url="u1",
            models=None,
            group_name="default",
            model_mapping=None,
            priority=0,
            tag="cch_provider_2",
            remark=None,
            channel_info=None,
            settings=None,
            test_model=None,
            auto_ban=1,
            other_info=None,
        ),
    ]

    result = repo.upsert_batch(batch)

    assert result.inserted == 1
    assert result.updated == 0
    assert result.skipped == 1


def test_channel_repository_rejects_unsafe_identifier() -> None:
    engine = _FakeEngine([])
    with pytest.raises(ValueError):
        SQLChannelRepository(engine, target_table="channels -- bad")
