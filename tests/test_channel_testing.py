from __future__ import annotations

from dataclasses import replace
import json

import httpx

from cch2newapi.app_config import TestingConfig as AppTestingConfig
from cch2newapi.channel_testing import OpenAIChannelTester
from cch2newapi.models import ChannelRecord


def _channel() -> ChannelRecord:
    return ChannelRecord(
        id=1,
        channel_type=1,
        key="secret",
        status=1,
        name="demo",
        weight=1,
        created_time=1,
        base_url="https://example.test/v1",
        models="gpt-5.2,gpt-5.4",
        group_name="default",
        model_mapping=None,
        priority=1,
        tag="cch_provider_1",
        remark=None,
        channel_info=None,
        settings=None,
        test_model="gpt-5.2",
        auto_ban=1,
        other_info=None,
    )


def test_channel_tester_marks_response_only() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        if request.url.path.endswith("/chat/completions"):
            return httpx.Response(500, text="chat failed")
        if payload["stream"] is True:
            return httpx.Response(503, text="stream also failed")
        return httpx.Response(200, json={"id": "resp_1"})

    tester = OpenAIChannelTester(
        config=AppTestingConfig(request_models=["gpt-5.2"]),
        transport=httpx.MockTransport(handler),
    )

    result = tester.test_channel(_channel())

    assert result.passed is True
    assert result.response_only is True
    assert result.stream_only is False
    assert 500 in result.status_codes
    assert all(item.duration_ms is not None for item in result.attempts)


def test_channel_tester_marks_stream_only_when_fallback_succeeds() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        if payload["stream"] is True:
            return httpx.Response(200, text="data: ok")
        return httpx.Response(404, text="non-stream unavailable")

    tester = OpenAIChannelTester(
        config=AppTestingConfig(request_models=["gpt-5.2"]),
        transport=httpx.MockTransport(handler),
    )

    result = tester.test_channel(_channel())

    assert result.passed is True
    assert result.stream_only is True
    assert result.response_only is False
    assert result.notes == ["Only stream fallback succeeded."]
    assert any(item.duration_ms is not None for item in result.attempts)


def test_channel_tester_reports_total_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="unauthorized")

    tester = OpenAIChannelTester(
        config=AppTestingConfig(request_models=["gpt-5.2"]),
        transport=httpx.MockTransport(handler),
    )

    result = tester.test_channel(_channel())

    assert result.passed is False
    assert result.inconclusive is False
    assert result.status_codes == [401]
    assert result.notes == ["All channel health probes failed."]
    assert all(item.duration_ms is not None for item in result.attempts)


def test_channel_tester_marks_transport_only_failures_as_inconclusive() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("[Errno 11001] getaddrinfo failed", request=request)

    tester = OpenAIChannelTester(
        config=AppTestingConfig(request_models=["gpt-5.2"]),
        transport=httpx.MockTransport(handler),
    )

    result = tester.test_channel(_channel())

    assert result.passed is False
    assert result.inconclusive is True
    assert result.status_codes == []
    assert result.notes == ["All channel health probes failed before receiving an HTTP response."]
    assert all(item.status_code is None for item in result.attempts)
    assert all(item.duration_ms is not None for item in result.attempts)


def test_channel_tester_tries_all_requested_models_and_passes_if_any_model_succeeds() -> None:
    seen_models: list[tuple[str, str, bool]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        model = payload["model"]
        seen_models.append((request.url.path, model, bool(payload["stream"])))
        if model == "gpt-5.4" and request.url.path.endswith("/chat/completions") and payload["stream"] is False:
            return httpx.Response(200, json={"id": "ok"})
        return httpx.Response(500, text=f"{model} failed")

    tester = OpenAIChannelTester(
        config=AppTestingConfig(request_models=["gpt-5.2", "gpt-5.4"]),
        transport=httpx.MockTransport(handler),
    )

    result = tester.test_channel(_channel(), request_models=["gpt-5.2", "gpt-5.4"])

    assert result.passed is True
    # gpt-5.2 should be fully attempted before moving on, and gpt-5.4 should still be attempted afterward.
    assert any(item[1] == "gpt-5.2" for item in seen_models)
    assert any(item[1] == "gpt-5.4" for item in seen_models)
    assert any(item.endpoint == "chat" and item.model == "gpt-5.4" and item.success for item in result.attempts)


def test_channel_tester_appends_v1_when_base_url_has_no_api_prefix() -> None:
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.path)
        return httpx.Response(200, json={"id": "ok"})

    channel = replace(_channel(), base_url="https://example.test")
    tester = OpenAIChannelTester(
        config=AppTestingConfig(request_models=["gpt-5.2"]),
        transport=httpx.MockTransport(handler),
    )

    result = tester.test_channel(channel)

    assert result.passed is True
    assert seen_paths == ["/v1/chat/completions", "/v1/responses"]
