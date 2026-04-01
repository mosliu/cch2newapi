from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import logging

from cch2newapi.models import ChannelMutation
from cch2newapi.repositories import SQLChannelAdminRepository, SQLProviderAdminRepository


@dataclass
class _FakeResult:
    rows: list[dict]
    rowcount: int = 0

    def mappings(self) -> "_FakeResult":
        return self

    def all(self) -> list[dict]:
        return self.rows


class _FakeConnection:
    def __init__(self, responses: Iterator[_FakeResult]):
        self._responses = responses
        self.executed: list[tuple[object, dict]] = []

    def execute(self, statement, params=None):  # noqa: ANN001
        self.executed.append((statement, params or {}))
        try:
            return next(self._responses)
        except StopIteration:
            return _FakeResult([], rowcount=0)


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


def test_channel_admin_repository_lists_channels() -> None:
    engine = _FakeEngine(
        [
            _FakeResult(
                [
                    {
                        "id": 1,
                        "channel_type": 1,
                        "key": "secret",
                        "status": 1,
                        "name": "demo",
                        "weight": 1,
                        "created_time": 1,
                        "base_url": "https://example.test/v1",
                        "models": "gpt-5.2",
                        "group_name": "default",
                        "model_mapping": None,
                        "priority": 1,
                        "tag": "cch_provider_1,ops",
                        "remark": None,
                        "channel_info": None,
                        "settings": None,
                        "test_model": "gpt-5.2",
                        "auto_ban": 1,
                        "other_info": None,
                    }
                ]
            )
        ]
    )
    repo = SQLChannelAdminRepository(engine, target_table="channels")

    rows = repo.list_channels()

    assert rows[0].name == "demo"
    assert rows[0].tag == "cch_provider_1,ops"


def test_channel_admin_repository_updates_and_deletes(caplog) -> None:  # noqa: ANN001
    caplog.set_level(logging.INFO)
    engine = _FakeEngine(
        [
            _FakeResult([], rowcount=1),
            _FakeResult(
                [
                    {"id": 9, "name": "alpha", "tag": "ops,cch_provider_9"},
                    {"id": 10, "name": "beta", "tag": "ops,cch_provider_10"},
                ]
            ),
            _FakeResult([], rowcount=2),
        ]
    )
    repo = SQLChannelAdminRepository(engine, target_table="channels")

    repo.update_channel(9, ChannelMutation(status=2, tag="不可用", group_name="ops", test_model="gpt-5.4", other_info="{}"))
    deleted = repo.delete_channels_by_ids([9, 10])

    update_sql = str(engine.connections[0].executed[0][0])
    update_params = engine.connections[0].executed[0][1]
    preview_params = engine.connections[1].executed[0][1]
    delete_params = engine.connections[1].executed[1][1]

    assert "`status` = :status" in update_sql
    assert update_params["id"] == 9
    assert update_params["tag"] == "不可用"
    assert preview_params["ids"] == [9, 10]
    assert delete_params["ids"] == [9, 10]
    assert deleted == 2
    assert "Deleting NewAPI channels: 9:alpha [ops,cch_provider_9], 10:beta [ops,cch_provider_10]" in caplog.text
    assert "Deleted 2 NewAPI channels" in caplog.text


def test_channel_admin_repository_logs_missing_ids(caplog) -> None:  # noqa: ANN001
    caplog.set_level(logging.INFO)
    engine = _FakeEngine(
        [
            _FakeResult([{"id": 9, "name": "alpha", "tag": "ops,cch_provider_9"}]),
            _FakeResult([], rowcount=1),
        ]
    )
    repo = SQLChannelAdminRepository(engine, target_table="channels")

    deleted = repo.delete_channels_by_ids([9, 11])

    assert deleted == 1
    assert "NewAPI channels not found for deletion: ids=[11]" in caplog.text


def test_provider_admin_repository_deletes_provider_ids(caplog) -> None:  # noqa: ANN001
    caplog.set_level(logging.INFO)
    engine = _FakeEngine(
        [
            _FakeResult([{"id": 5, "name": "provider-5", "group_tag": "ops"}]),
            _FakeResult([], rowcount=1),
        ]
    )
    repo = SQLProviderAdminRepository(engine, source_table="public.providers")

    deleted = repo.delete_providers_by_ids([5])

    assert engine.connections[0].executed[0][1]["ids"] == [5]
    assert engine.connections[0].executed[1][1]["ids"] == [5]
    assert deleted == 1
    assert "Deleting CCH providers: 5:provider-5 [group=ops]" in caplog.text
    assert "Deleted 1 CCH providers" in caplog.text
