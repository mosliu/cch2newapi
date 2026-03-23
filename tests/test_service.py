from __future__ import annotations

from datetime import datetime, timezone

from cch2newapi.config import SyncSettings
from cch2newapi.models import ChannelPayload, ProviderRecord, UpsertResult
from cch2newapi.service import SyncService


def _settings() -> SyncSettings:
    return SyncSettings(
        source_dsn="postgresql+psycopg://u:p@localhost:5432/cch",
        target_dsn="mysql+pymysql://u:p@localhost:3306/newapi",
    )


def _provider(provider_id: int, *, key: str = "k") -> ProviderRecord:
    return ProviderRecord(
        id=provider_id,
        name=f"provider-{provider_id}",
        description=None,
        url=f"https://example-{provider_id}.com",
        key=key,
        is_enabled=True,
        weight=1,
        priority=0,
        group_tag="default",
        provider_type="claude",
        model_redirects=None,
        allowed_models=None,
        created_at=datetime(2026, 3, 20, tzinfo=timezone.utc),
        updated_at=datetime(2026, 3, 20, tzinfo=timezone.utc),
        deleted_at=None,
    )


class FakeProviderRepository:
    def __init__(self, batches: list[list[ProviderRecord]]):
        self._batches = batches

    def iter_providers(self, *, batch_size: int, since):  # noqa: ANN001
        for batch in self._batches:
            yield batch


class FakeChannelRepository:
    def __init__(self, result: UpsertResult):
        self.result = result
        self.calls: list[list[ChannelPayload]] = []

    def upsert_batch(self, channels):
        self.calls.append(list(channels))
        return self.result


def test_sync_service_dry_run() -> None:
    provider_repo = FakeProviderRepository([[_provider(1), _provider(2)]])
    channel_repo = FakeChannelRepository(UpsertResult(inserted=2))

    service = SyncService(
        provider_repository=provider_repo,
        channel_repository=channel_repo,
        settings=_settings(),
    )
    stats = service.run(dry_run=True)

    assert stats.dry_run is True
    assert stats.read == 2
    assert stats.transformed == 2
    assert stats.skipped == 2
    assert len(channel_repo.calls) == 0


def test_sync_service_write_path() -> None:
    provider_repo = FakeProviderRepository([[_provider(10)], [_provider(11)]])
    channel_repo = FakeChannelRepository(UpsertResult(inserted=1, updated=0, skipped=0, failed=0))

    service = SyncService(
        provider_repository=provider_repo,
        channel_repository=channel_repo,
        settings=_settings(),
    )
    stats = service.run(dry_run=False)

    assert stats.batches == 2
    assert stats.read == 2
    assert stats.inserted == 2
    assert stats.updated == 0
    assert len(channel_repo.calls) == 2


def test_sync_service_mapping_error() -> None:
    provider_repo = FakeProviderRepository([[_provider(1, key=" "), _provider(2)]])
    channel_repo = FakeChannelRepository(UpsertResult(inserted=1, updated=0, skipped=0, failed=0))

    service = SyncService(
        provider_repository=provider_repo,
        channel_repository=channel_repo,
        settings=_settings(),
    )
    stats = service.run(dry_run=False)

    assert stats.read == 2
    assert stats.transformed == 1
    assert stats.failed == 1
    assert len(stats.errors) == 1
