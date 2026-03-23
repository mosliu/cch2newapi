"""Domain models for provider extraction and channel loading."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class ProviderRecord:
    """Minimal source provider fields used by the sync pipeline."""

    id: int
    name: str
    url: str
    key: str
    is_enabled: bool
    weight: int
    priority: int
    provider_type: str
    description: str | None = None
    group_tag: str | None = None
    model_redirects: object | None = None
    allowed_models: object | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None
    provider_vendor_id: int | None = None
    cost_multiplier: Decimal | None = None
    limit_5h_usd: Decimal | None = None
    limit_daily_usd: Decimal | None = None
    limit_weekly_usd: Decimal | None = None
    limit_monthly_usd: Decimal | None = None
    limit_total_usd: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ChannelPayload:
    """Target payload to be inserted/updated into `channels`."""

    channel_type: int
    key: str
    status: int
    name: str | None
    weight: int
    created_time: int | None
    base_url: str
    models: str | None
    group_name: str
    model_mapping: str | None
    priority: int
    tag: str
    remark: str | None
    channel_info: str | None
    settings: str | None
    test_model: str | None
    auto_ban: int
    other_info: str | None = None


@dataclass(slots=True)
class UpsertResult:
    """Result summary for one write batch."""

    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass(slots=True)
class SyncStats:
    """Global stats for one sync execution."""

    read: int = 0
    transformed: int = 0
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0
    batches: int = 0
    dry_run: bool = False
    errors: list[str] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return self.failed > 0
