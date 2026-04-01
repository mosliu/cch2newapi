from __future__ import annotations

from datetime import datetime, timezone

from cch2newapi.tagging import (
    build_tested_at_tag,
    contains_any_tag,
    extract_latest_tested_at,
    find_sync_provider_id,
    is_tested_at_tag,
    join_tokens,
    merge_groups,
    model_matches,
    remove_tested_at_tags,
    split_models,
    split_tokens,
    strip_health_tags,
    was_tested_recently,
)


def test_split_tokens_and_join_tokens() -> None:
    tokens = split_tokens(" alpha, beta；gamma |delta\nomega ")

    assert tokens == ["alpha", "beta；gamma", "delta", "omega"]
    assert join_tokens(["alpha", "beta", "alpha"]) == "alpha,beta"


def test_split_models_supports_json_and_plain_text() -> None:
    assert split_models('["gpt-5.2", "gpt-5.4"]') == ["gpt-5.2", "gpt-5.4"]
    assert split_models("gpt-5.2,gpt-5.4") == ["gpt-5.2", "gpt-5.4"]


def test_model_match_group_and_tag_helpers() -> None:
    assert model_matches("gpt-5.2,gpt-5.4", ["gpt-5.2"]) is True
    assert model_matches("claude-3-5-sonnet", ["gpt-5.2"]) is False
    assert contains_any_tag("cch_provider_1,不可用", ["不可用"]) is True
    assert merge_groups("ops,review", "ops") == "ops,review"
    assert merge_groups("ops,review", "nightly") == "ops,review,nightly"


def test_strip_health_tags_and_find_sync_provider_id() -> None:
    assert strip_health_tags("cch_provider_9,不可用,401,ops", ["不可用", "仅流式"]) == ["cch_provider_9", "ops"]
    assert find_sync_provider_id("ops,cch_provider_12,不可用") == 12


def test_tested_at_tag_helpers() -> None:
    now = datetime(2026, 3, 30, 9, 30, tzinfo=timezone.utc)
    tag = build_tested_at_tag(1774862640)

    assert is_tested_at_tag(tag) is True
    assert extract_latest_tested_at(f"ops,{tag},tested_at:1774860000") == 1774862640
    assert remove_tested_at_tags(f"ops,{tag},tested_at:1774860000") == ["ops"]
    assert was_tested_recently(tag, skip_recent_minutes=10, now=now) is True
    assert was_tested_recently(tag, skip_recent_minutes=1, now=now) is False
