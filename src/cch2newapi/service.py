"""Sync orchestration service."""

from __future__ import annotations

import logging
from datetime import datetime

from .config import SyncSettings
from .mapper import provider_to_channel
from .models import SyncStats
from .repositories import ChannelRepository, ProviderRepository

LOG = logging.getLogger(__name__)


class SyncService:
    """Extract providers, transform, then load channels."""

    def __init__(
        self,
        *,
        provider_repository: ProviderRepository,
        channel_repository: ChannelRepository,
        settings: SyncSettings,
    ):
        self._provider_repository = provider_repository
        self._channel_repository = channel_repository
        self._settings = settings

    def run(self, *, since: datetime | None = None, dry_run: bool | None = None) -> SyncStats:
        stats = SyncStats()
        stats.dry_run = self._settings.dry_run if dry_run is None else dry_run

        for provider_batch in self._provider_repository.iter_providers(
            batch_size=self._settings.batch_size,
            since=since if since is not None else self._settings.since,
        ):
            stats.batches += 1
            stats.read += len(provider_batch)
            mapped_batch = []

            for provider in provider_batch:
                try:
                    mapped = provider_to_channel(provider, self._settings)
                    mapped_batch.append(mapped)
                    stats.transformed += 1
                except ValueError as exc:
                    stats.failed += 1
                    message = f"provider_id={provider.id}: {exc!s}"
                    stats.errors.append(message)
                    LOG.warning("Skip provider due to mapping error: %s", message)

            if not mapped_batch:
                continue

            if stats.dry_run:
                stats.skipped += len(mapped_batch)
                LOG.info("Dry-run batch=%s transformed=%s", stats.batches, len(mapped_batch))
                continue

            write_result = self._channel_repository.upsert_batch(mapped_batch)
            stats.inserted += write_result.inserted
            stats.updated += write_result.updated
            stats.skipped += write_result.skipped
            stats.failed += write_result.failed
            stats.errors.extend(write_result.errors)

            LOG.info(
                "Batch=%s read=%s transformed=%s inserted=%s updated=%s failed=%s",
                stats.batches,
                len(provider_batch),
                len(mapped_batch),
                write_result.inserted,
                write_result.updated,
                write_result.failed,
            )

        return stats


__all__ = ["SyncService"]
