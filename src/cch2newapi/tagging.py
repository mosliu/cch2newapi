"""Helpers for tag, group, and model matching operations."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone

SYNC_TAG_PREFIX = "cch_provider_"
DEFAULT_TESTED_AT_TAG_PREFIX = "tested_at:"
_TOKEN_SPLIT_RE = re.compile(r"[,;|，\n]+")
_HTTP_CODE_RE = re.compile(r"^\d{3}$")


def split_tokens(value: str | None) -> list[str]:
    """Split a comma-like list while preserving input order."""
    if value is None:
        return []
    tokens = _TOKEN_SPLIT_RE.split(value.strip())
    return [token.strip() for token in tokens if token.strip()]


def unique_preserve_order(items: Iterable[str]) -> list[str]:
    """Remove duplicates without reordering surviving entries."""
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        ordered.append(item)
    return ordered


def join_tokens(items: Iterable[str]) -> str:
    """Join tokens into the canonical comma-separated storage format."""
    return ",".join(unique_preserve_order(item.strip() for item in items if item and item.strip()))


def split_models(value: str | None) -> list[str]:
    """Parse channel model fields from plain text or JSON arrays."""
    if value is None:
        return []

    text_value = value.strip()
    if not text_value:
        return []

    if text_value.startswith("["):
        try:
            parsed = json.loads(text_value)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]

    return [item.strip() for item in text_value.split(",") if item.strip()]


def model_matches(models_value: str | None, required_models: Sequence[str] | None) -> bool:
    """Check whether channel models contain any required model token."""
    required = [item.strip().lower() for item in required_models or [] if item and item.strip()]
    if not required:
        return True

    available = [item.lower() for item in split_models(models_value)]
    return any(required_model in model or model in required_model for model in available for required_model in required)


def contains_any_tag(value: str | None, selected_tags: Sequence[str] | None) -> bool:
    """Return ``True`` when any requested tag is present."""
    requested = [item.strip() for item in selected_tags or [] if item and item.strip()]
    if not requested:
        return True

    existing = set(split_tokens(value))
    return any(tag in existing for tag in requested)


def merge_groups(existing_group: str | None, new_group: str) -> str:
    """Append a group token without losing existing group assignments."""
    return join_tokens([*split_tokens(existing_group), new_group])


def is_health_code(value: str) -> bool:
    """Return ``True`` for HTTP status-code style tags."""
    return bool(_HTTP_CODE_RE.match(value))


def strip_health_tags(existing_tags: str | None, health_tags: Sequence[str]) -> list[str]:
    """Remove automated health tags while preserving custom labels and sync keys."""
    health_tag_set = {item.strip() for item in health_tags if item and item.strip()}
    return [item for item in split_tokens(existing_tags) if item not in health_tag_set and not is_health_code(item)]


def find_sync_provider_id(tag_value: str | None) -> int | None:
    """Extract the CCH provider id from the sync tag when present."""
    for tag in split_tokens(tag_value):
        if not tag.startswith(SYNC_TAG_PREFIX):
            continue
        suffix = tag.removeprefix(SYNC_TAG_PREFIX)
        if suffix.isdigit():
            return int(suffix)
    return None


def build_tested_at_tag(
    timestamp: datetime | int,
    *,
    prefix: str = DEFAULT_TESTED_AT_TAG_PREFIX,
) -> str:
    """Build a timestamp tag used to track the latest completed channel test."""
    if isinstance(timestamp, datetime):
        epoch_seconds = int(timestamp.astimezone(timezone.utc).timestamp())
    else:
        epoch_seconds = int(timestamp)
    return f"{prefix}{epoch_seconds}"


def is_tested_at_tag(tag: str, *, prefix: str = DEFAULT_TESTED_AT_TAG_PREFIX) -> bool:
    """Return ``True`` when a tag matches the timestamp-test prefix format."""
    if not tag.startswith(prefix):
        return False
    suffix = tag.removeprefix(prefix)
    return suffix.isdigit()


def extract_latest_tested_at(
    tag_value: str | None,
    *,
    prefix: str = DEFAULT_TESTED_AT_TAG_PREFIX,
) -> int | None:
    """Return the newest tested-at timestamp encoded in tags, if any."""
    timestamps = [int(tag.removeprefix(prefix)) for tag in split_tokens(tag_value) if is_tested_at_tag(tag, prefix=prefix)]
    if not timestamps:
        return None
    return max(timestamps)


def remove_tested_at_tags(
    tag_value: str | None,
    *,
    prefix: str = DEFAULT_TESTED_AT_TAG_PREFIX,
) -> list[str]:
    """Drop all previous tested-at tags while preserving the rest."""
    return [tag for tag in split_tokens(tag_value) if not is_tested_at_tag(tag, prefix=prefix)]


def was_tested_recently(
    tag_value: str | None,
    *,
    skip_recent_minutes: int,
    now: datetime,
    prefix: str = DEFAULT_TESTED_AT_TAG_PREFIX,
) -> bool:
    """Check whether the encoded tested-at tag falls inside the skip window."""
    if skip_recent_minutes <= 0:
        return False
    latest = extract_latest_tested_at(tag_value, prefix=prefix)
    if latest is None:
        return False
    return (int(now.astimezone(timezone.utc).timestamp()) - latest) < skip_recent_minutes * 60


__all__ = [
    "DEFAULT_TESTED_AT_TAG_PREFIX",
    "SYNC_TAG_PREFIX",
    "build_tested_at_tag",
    "contains_any_tag",
    "extract_latest_tested_at",
    "find_sync_provider_id",
    "is_health_code",
    "is_tested_at_tag",
    "join_tokens",
    "merge_groups",
    "model_matches",
    "remove_tested_at_tags",
    "split_models",
    "split_tokens",
    "strip_health_tags",
    "unique_preserve_order",
    "was_tested_recently",
]
