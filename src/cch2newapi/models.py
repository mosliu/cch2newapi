"""Domain models for provider extraction and channel loading."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class ProviderRecord:
    """CCH provider row aligned to the current providers DDL."""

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
    limit_concurrent_sessions: int | None = None
    tpm: int | None = None
    rpm: int | None = None
    rpd: int | None = None
    cc: int | None = None
    circuit_breaker_failure_threshold: int | None = None
    circuit_breaker_open_duration: int | None = None
    circuit_breaker_half_open_success_threshold: int | None = None
    proxy_url: str | None = None
    proxy_fallback_to_direct: bool | None = None
    codex_instructions_strategy: str | None = None
    website_url: str | None = None
    favicon_url: str | None = None
    first_byte_timeout_streaming_ms: int | None = None
    streaming_idle_timeout_ms: int | None = None
    request_timeout_non_streaming_ms: int | None = None
    mcp_passthrough_type: str | None = None
    mcp_passthrough_url: str | None = None
    daily_reset_mode: str | None = None
    daily_reset_time: str | None = None
    max_retry_attempts: int | None = None
    cache_ttl_preference: str | None = None
    preserve_client_ip: bool | None = None
    context_1m_preference: str | None = None
    total_cost_reset_at: datetime | None = None
    codex_reasoning_effort_preference: str | None = None
    codex_reasoning_summary_preference: str | None = None
    codex_text_verbosity_preference: str | None = None
    codex_parallel_tool_calls_preference: str | None = None
    anthropic_max_tokens_preference: str | None = None
    anthropic_thinking_budget_preference: str | None = None
    gemini_google_search_preference: str | None = None
    group_priorities: object | None = None
    anthropic_adaptive_thinking: object | None = None
    swap_cache_ttl_billing: bool | None = None
    allowed_clients: object | None = None
    blocked_clients: object | None = None
    active_time_start: str | None = None
    active_time_end: str | None = None
    codex_service_tier_preference: str | None = None


@dataclass(frozen=True, slots=True)
class ChannelPayload:
    """Target payload aligned to the current channels DDL."""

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
    open_ai_organization: str | None = None
    test_time: int | None = None
    response_time: int | None = None
    other: str | None = None
    balance: float | None = None
    balance_updated_time: int | None = None
    used_quota: int | None = None
    status_code_mapping: str | None = None
    setting: str | None = None
    param_override: str | None = None
    header_override: str | None = None


@dataclass(frozen=True, slots=True)
class ChannelRecord:
    """Channel row used by admin/testing workflows."""

    id: int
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
    open_ai_organization: str | None = None
    test_time: int | None = None
    response_time: int | None = None
    other: str | None = None
    balance: float | None = None
    balance_updated_time: int | None = None
    used_quota: int | None = None
    status_code_mapping: str | None = None
    setting: str | None = None
    param_override: str | None = None
    header_override: str | None = None


@dataclass(frozen=True, slots=True)
class ChannelMutation:
    """Mutable channel fields updated by admin workflows."""

    status: int | None = None
    tag: str | None = None
    group_name: str | None = None
    test_model: str | None = None
    other_info: str | None = None
    channel_info: str | None = None
    settings: str | None = None
    setting: str | None = None
    param_override: str | None = None
    header_override: str | None = None
    status_code_mapping: str | None = None
    other: str | None = None
    test_time: int | None = None
    response_time: int | None = None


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


@dataclass(slots=True)
class ChannelTestAttempt:
    """One request attempt against an OpenAI-compatible endpoint."""

    endpoint: str
    model: str
    stream: bool
    success: bool
    status_code: int | None = None
    message: str | None = None
    duration_ms: int | None = None


@dataclass(slots=True)
class ChannelHealthCheck:
    """Computed health outcome for one channel after running probes."""

    passed: bool
    inconclusive: bool = False
    stream_only: bool = False
    response_only: bool = False
    status_codes: list[int] = field(default_factory=list)
    attempts: list[ChannelTestAttempt] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ChannelTestResult:
    """Persisted testing result presented to API/UI callers."""

    channel_id: int
    channel_name: str | None
    base_url: str
    passed: bool
    status_after: int
    tags_after: list[str] = field(default_factory=list)
    group_after: str | None = None
    test_time: int | None = None
    response_time: int | None = None
    status_codes: list[int] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    attempts: list[ChannelTestAttempt] = field(default_factory=list)


@dataclass(slots=True)
class ChannelTestRunSummary:
    """Aggregate result for one channel-testing run."""

    dry_run: bool = False
    matched: int = 0
    skipped_recent: int = 0
    tested: int = 0
    passed: int = 0
    failed: int = 0
    updated: int = 0
    results: list[ChannelTestResult] = field(default_factory=list)


@dataclass(slots=True)
class ChannelOperationResult:
    """Result for bulk channel maintenance operations."""

    matched: int = 0
    updated: int = 0
    deleted_channels: int = 0
    deleted_providers: int = 0
    dry_run: bool = False
    errors: list[str] = field(default_factory=list)
