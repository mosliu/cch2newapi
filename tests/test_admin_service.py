from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging

from cch2newapi.admin_service import ChannelControlService
from cch2newapi.app_config import AppConfig
from cch2newapi.config import SyncSettings
from cch2newapi.models import (
    ChannelHealthCheck,
    ChannelMutation,
    ChannelRecord,
    ChannelTestAttempt,
    SyncStats,
)


def _settings() -> SyncSettings:
    return SyncSettings(
        source_dsn="postgresql+psycopg://u:p@localhost:5432/cch",
        target_dsn="mysql+pymysql://u:p@localhost:3306/newapi",
    )


def _channel(
    channel_id: int,
    *,
    status: int = 1,
    tag: str = "",
    models: str = "gpt-5.2",
    group_name: str = "default",
) -> ChannelRecord:
    return ChannelRecord(
        id=channel_id,
        channel_type=1,
        key=f"secret-{channel_id}",
        status=status,
        name=f"channel-{channel_id}",
        weight=1,
        created_time=1,
        base_url=f"https://example-{channel_id}.test/v1",
        models=models,
        group_name=group_name,
        model_mapping=None,
        priority=1,
        tag=tag,
        remark=None,
        channel_info=None,
        settings=None,
        test_model="gpt-5.2",
        auto_ban=1,
        other_info=None,
        setting=None,
        param_override=None,
        header_override=None,
    )


class FakeChannelRepository:
    def __init__(self, channels):
        self.channels = list(channels)
        self.updated: list[tuple[int, ChannelMutation]] = []
        self.deleted: list[list[int]] = []

    def list_channels(self):
        return list(self.channels)

    def update_channel(self, channel_id: int, mutation: ChannelMutation) -> None:
        self.updated.append((channel_id, mutation))

    def delete_channels_by_ids(self, channel_ids):
        ids = list(channel_ids)
        self.deleted.append(ids)
        return len(ids)


class FakeProviderRepository:
    def __init__(self):
        self.deleted: list[list[int]] = []

    def delete_providers_by_ids(self, provider_ids):
        ids = list(provider_ids)
        self.deleted.append(ids)
        return len(ids)


class FakeTester:
    def __init__(self, outcomes):
        self.outcomes = outcomes

    def test_channel(self, channel, request_models):  # noqa: ANN001
        return self.outcomes[channel.id]


def test_service_sync_list_and_summary(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "prd.md").write_text("# prd\n", encoding="utf-8")

    captured = {"settings": None}

    def sync_runner(settings):  # noqa: ANN001
        captured["settings"] = settings
        return SyncStats(read=2, transformed=2, inserted=2)

    repo = FakeChannelRepository(
        [
            _channel(1, tag="cch_provider_1,ops", models="gpt-5.2"),
            _channel(2, status=2, tag="仅response,ops", models="claude-3-5-sonnet"),
        ]
    )
    service = ChannelControlService(
        settings=_settings(),
        app_config=AppConfig(),
        sync_runner=sync_runner,
        channel_repository=repo,
        provider_repository=FakeProviderRepository(),
        tester=FakeTester({}),
    )

    stats = service.run_sync(dry_run=False, batch_size=10, include_deleted=True)
    filtered = service.list_channels(selected_tags=["ops"], active_only=True, match_models=["gpt-5.2"])
    summary = service.channel_summary()

    assert stats.inserted == 2
    assert captured["settings"].batch_size == 10
    assert captured["settings"].include_deleted is True
    assert len(filtered) == 1
    assert summary["total_channels"] == 2
    assert summary["active_channels"] == 1


def test_service_run_channel_tests_add_group_delete_and_docs(monkeypatch, tmp_path, caplog) -> None:  # noqa: ANN001
    caplog.set_level(logging.INFO)
    monkeypatch.chdir(tmp_path)
    docs_dir = tmp_path / "docs"
    logs_dir = tmp_path / "logs"
    docs_dir.mkdir()
    logs_dir.mkdir()
    (docs_dir / "prd.md").write_text("# PRD\n", encoding="utf-8")
    (docs_dir / "plan.md").write_text("# PLAN\n", encoding="utf-8")
    (docs_dir / "questions.md").write_text("# QUESTIONS\n", encoding="utf-8")
    (logs_dir / "cch2newapi.log").write_text("a\nb\nc\n", encoding="utf-8")

    repo = FakeChannelRepository(
        [
            _channel(1, tag="cch_provider_1,ops"),
            _channel(2, tag="cch_provider_2,ops"),
        ]
    )
    provider_repo = FakeProviderRepository()
    service = ChannelControlService(
        settings=_settings(),
        app_config=AppConfig.model_validate(
            {
                "paths": {
                    "plan_path": "docs/plan.md",
                    "question_log_path": "docs/questions.md",
                    "log_path": "logs/cch2newapi.log",
                }
            }
        ),
        sync_runner=lambda settings: SyncStats(),  # noqa: ARG005
        channel_repository=repo,
        provider_repository=provider_repo,
        tester=FakeTester(
            {
                1: ChannelHealthCheck(
                    passed=True,
                    response_only=True,
                    attempts=[
                        ChannelTestAttempt(
                            endpoint="responses",
                            model="gpt-5.2",
                            stream=False,
                            success=True,
                            duration_ms=320,
                        )
                    ],
                ),
                2: ChannelHealthCheck(
                    passed=False,
                    status_codes=[401],
                    attempts=[
                        ChannelTestAttempt(
                            endpoint="chat",
                            model="gpt-5.2",
                            stream=False,
                            success=False,
                            duration_ms=410,
                        )
                    ],
                ),
            }
        ),
    )

    test_summary = service.run_channel_tests(request_models=["gpt-5.2"], dry_run=False)
    group_result = service.add_group_by_tags(selected_tags=["ops"], group_name="nightly", dry_run=False)
    delete_result = service.delete_by_tags(selected_tags=["ops"], delete_newapi=True, delete_cch=True, dry_run=False)
    logs = service.read_recent_logs(line_count=2)
    prd_doc = service.read_document("prd")
    plan_doc = service.read_document("plan")
    question_doc = service.read_document("questions")

    assert test_summary.tested == 2
    assert test_summary.passed == 1
    assert test_summary.failed == 1
    updates = {channel_id: mutation for channel_id, mutation in repo.updated[:2]}
    assert updates[1].tag.startswith("cch_provider_1,ops,200,仅response,tested_at:")
    assert updates[2].status == 2
    assert updates[2].tag.startswith("cch_provider_2,ops,不可用,401,tested_at:")
    assert updates[1].test_time is not None
    assert updates[1].response_time is not None
    assert "health_check" in updates[1].other_info
    assert group_result.updated == 2
    assert delete_result.deleted_channels == 2
    assert delete_result.deleted_providers == 2
    assert "Delete-by-tag matched 2 channels for tags=['ops']" in caplog.text
    assert "Delete-by-tag completed newapi=2/2 cch=2/2 for tags=['ops']" in caplog.text
    assert logs == ["b", "c"]
    assert prd_doc["content"].startswith("# PRD")
    assert plan_doc["content"].startswith("# PLAN")
    assert question_doc["content"].startswith("# QUESTIONS")


def test_service_dry_run_delete_and_missing_doc(monkeypatch, tmp_path, caplog) -> None:  # noqa: ANN001
    caplog.set_level(logging.INFO)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "prd.md").write_text("# PRD\n", encoding="utf-8")

    service = ChannelControlService(
        settings=_settings(),
        app_config=AppConfig.model_validate({"paths": {"plan_path": "docs/plan.md", "question_log_path": "docs/questions.md"}}),
        sync_runner=lambda settings: SyncStats(),  # noqa: ARG005
        channel_repository=FakeChannelRepository([_channel(1, tag="cch_provider_1,ops")]),
        provider_repository=FakeProviderRepository(),
        tester=FakeTester(
            {
                1: ChannelHealthCheck(
                    passed=True,
                    stream_only=True,
                    attempts=[
                        ChannelTestAttempt(
                            endpoint="chat",
                            model="gpt-5.2",
                            stream=True,
                            success=True,
                            duration_ms=280,
                        )
                    ],
                )
            }
        ),
    )

    summary = service.run_channel_tests(request_models=["gpt-5.2"], dry_run=True)
    delete_result = service.delete_by_tags(selected_tags=["ops"], delete_newapi=True, delete_cch=True, dry_run=True)

    assert summary.updated == 0
    assert summary.results[0].tags_after[:4] == ["cch_provider_1", "ops", "200", "仅流式"]
    assert summary.results[0].tags_after[4].startswith("tested_at:")
    assert summary.results[0].test_time is not None
    assert summary.results[0].response_time == 280
    assert delete_result.deleted_channels == 1
    assert delete_result.deleted_providers == 1
    assert "Delete-by-tag dry-run newapi=True cch=True channels=1 providers=1" in caplog.text
    assert service.read_document("plan")["content"] == ""


def test_service_inconclusive_failures_do_not_disable_channels(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "prd.md").write_text("# PRD\n", encoding="utf-8")

    repo = FakeChannelRepository(
        [
            _channel(1, tag="cch_provider_1,ops,不可用,401,tested_at:1774873125"),
        ]
    )
    service = ChannelControlService(
        settings=_settings(),
        app_config=AppConfig(),
        sync_runner=lambda settings: SyncStats(),  # noqa: ARG005
        channel_repository=repo,
        provider_repository=FakeProviderRepository(),
        tester=FakeTester(
            {
                1: ChannelHealthCheck(
                    passed=False,
                    inconclusive=True,
                    attempts=[
                        ChannelTestAttempt(
                            endpoint="chat",
                            model="gpt-5.2",
                            stream=False,
                            success=False,
                            message="[Errno 11001] getaddrinfo failed",
                            duration_ms=222,
                        )
                    ],
                    notes=["All channel health probes failed before receiving an HTTP response."],
                )
            }
        ),
    )

    summary = service.run_channel_tests(request_models=["gpt-5.2"], dry_run=False)

    assert summary.tested == 1
    assert summary.failed == 1
    update = repo.updated[0][1]
    assert update.status == 1
    assert update.tag.startswith("cch_provider_1,ops,tested_at:")
    assert "不可用" not in update.tag
    assert "401" not in update.tag
    assert '"inconclusive": true' in update.other_info


def test_service_skips_recently_tested_channels_and_uses_configured_concurrency(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "prd.md").write_text("# PRD\n", encoding="utf-8")

    now = datetime.now(tz=timezone.utc)
    recent_tag = f"cch_provider_1,ops,tested_at:{int((now - timedelta(minutes=5)).timestamp())}"
    stale_tag = f"cch_provider_2,ops,tested_at:{int((now - timedelta(minutes=90)).timestamp())}"
    stale_tag_2 = f"cch_provider_3,ops,tested_at:{int((now - timedelta(minutes=120)).timestamp())}"
    repo = FakeChannelRepository([_channel(1, tag=recent_tag), _channel(2, tag=stale_tag), _channel(3, tag=stale_tag_2)])

    captured = {"max_workers": None}

    class FakeFuture:
        def __init__(self, result):
            self._result = result

        def result(self):
            return self._result

    class FakeExecutor:
        def __init__(self, *, max_workers):
            captured["max_workers"] = max_workers

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):  # noqa: ANN001
            return None

        def submit(self, fn, channel, *, request_models):  # noqa: ANN001
            return FakeFuture(fn(channel, request_models=request_models))

    monkeypatch.setattr("cch2newapi.admin_service.ThreadPoolExecutor", FakeExecutor)
    monkeypatch.setattr("cch2newapi.admin_service.as_completed", lambda futures: list(futures)[::-1])

    service = ChannelControlService(
        settings=_settings(),
        app_config=AppConfig.model_validate({"testing": {"max_concurrency": 7, "skip_recent_minutes": 30}}),
        sync_runner=lambda settings: SyncStats(),  # noqa: ARG005
        channel_repository=repo,
        provider_repository=FakeProviderRepository(),
        tester=FakeTester(
            {
                1: ChannelHealthCheck(passed=True),
                2: ChannelHealthCheck(
                    passed=True,
                    attempts=[ChannelTestAttempt(endpoint="chat", model="gpt-5.2", stream=False, success=True, duration_ms=123)],
                ),
                3: ChannelHealthCheck(
                    passed=False,
                    status_codes=[403],
                    attempts=[ChannelTestAttempt(endpoint="responses", model="gpt-5.2", stream=False, success=False, duration_ms=222)],
                ),
            }
        ),
    )

    summary = service.run_channel_tests(request_models=["gpt-5.2"], dry_run=False)

    assert summary.matched == 3
    assert summary.skipped_recent == 1
    assert summary.tested == 2
    assert [result.channel_id for result in summary.results] == [2, 3]
    assert captured["max_workers"] == 2
    assert {item[0] for item in repo.updated} == {2, 3}
