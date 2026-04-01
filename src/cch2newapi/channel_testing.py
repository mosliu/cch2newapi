"""Channel health-check logic for OpenAI-compatible endpoints."""

from __future__ import annotations

from collections.abc import Sequence
from time import perf_counter
from urllib.parse import urlsplit, urlunsplit

import httpx

from .app_config import TestingConfig
from .models import ChannelHealthCheck, ChannelRecord, ChannelTestAttempt


class OpenAIChannelTester:
    """Test a channel by probing chat and responses APIs."""

    def __init__(
        self,
        *,
        config: TestingConfig,
        transport: httpx.BaseTransport | None = None,
    ):
        self._config = config
        self._transport = transport

    def test_channel(self, channel: ChannelRecord, *, request_models: Sequence[str] | None = None) -> ChannelHealthCheck:
        """Run all configured probes against the provided channel."""
        models = list(dict.fromkeys(item for item in (request_models or self._config.request_models) if item))
        attempts: list[ChannelTestAttempt] = []

        for model in models:
            attempts.extend(self._run_endpoint_sequence(channel, model=model, endpoint="chat"))
            attempts.extend(self._run_endpoint_sequence(channel, model=model, endpoint="responses"))

        chat_success = any(item.endpoint == "chat" and item.success for item in attempts)
        responses_success = any(item.endpoint == "responses" and item.success for item in attempts)
        any_success = any(item.success for item in attempts)
        non_stream_success = any(item.success and not item.stream for item in attempts)
        stream_success = any(item.success and item.stream for item in attempts)
        received_http_response = any(item.status_code is not None for item in attempts)
        status_codes = sorted({item.status_code for item in attempts if item.status_code is not None})
        inconclusive = not any_success and not received_http_response

        notes: list[str] = []
        if stream_success and not non_stream_success:
            notes.append("Only stream fallback succeeded.")
        if responses_success and not chat_success:
            notes.append("Responses API succeeded while chat API failed.")
        if inconclusive:
            notes.append("All channel health probes failed before receiving an HTTP response.")
        elif not any_success:
            notes.append("All channel health probes failed.")

        return ChannelHealthCheck(
            passed=any_success,
            inconclusive=inconclusive,
            stream_only=stream_success and not non_stream_success,
            response_only=responses_success and not chat_success,
            status_codes=status_codes,
            attempts=attempts,
            notes=notes,
        )

    def _run_endpoint_sequence(self, channel: ChannelRecord, *, model: str, endpoint: str) -> list[ChannelTestAttempt]:
        """Run the default request and a stream fallback when needed."""
        primary = self._perform_request(channel, model=model, endpoint=endpoint, stream=False)
        attempts = [primary]
        if primary.success:
            return attempts

        attempts.append(self._perform_request(channel, model=model, endpoint=endpoint, stream=True))
        return attempts

    def _perform_request(
        self,
        channel: ChannelRecord,
        *,
        model: str,
        endpoint: str,
        stream: bool,
    ) -> ChannelTestAttempt:
        """Execute one HTTP call and record the outcome."""
        url = f"{self._api_base_url(channel.base_url)}{self._path_for(endpoint)}"
        payload = self._payload_for(endpoint, model=model, stream=stream)
        headers = {
            "Authorization": f"Bearer {channel.key}",
            "Content-Type": "application/json",
        }

        try:
            started_at = perf_counter()
            with httpx.Client(
                timeout=self._config.timeout_seconds,
                verify=self._config.verify_ssl,
                transport=self._transport,
                follow_redirects=True,
            ) as client:
                if stream:
                    with client.stream("POST", url, headers=headers, json=payload) as response:
                        body_preview = "".join(chunk for chunk in response.iter_text())[:300]
                        success = response.is_success
                        message = None if success else body_preview or response.reason_phrase
                        return ChannelTestAttempt(
                            endpoint=endpoint,
                            model=model,
                            stream=True,
                            success=success,
                            status_code=response.status_code,
                            message=message,
                            duration_ms=int((perf_counter() - started_at) * 1000),
                        )

                response = client.post(url, headers=headers, json=payload)
                success = response.is_success
                message = None if success else response.text[:300] or response.reason_phrase
                return ChannelTestAttempt(
                    endpoint=endpoint,
                    model=model,
                    stream=False,
                    success=success,
                    status_code=response.status_code,
                    message=message,
                    duration_ms=int((perf_counter() - started_at) * 1000),
                )
        except httpx.HTTPError as exc:
            return ChannelTestAttempt(
                endpoint=endpoint,
                model=model,
                stream=stream,
                success=False,
                message=str(exc),
                duration_ms=int((perf_counter() - started_at) * 1000),
            )

    def _path_for(self, endpoint: str) -> str:
        """Resolve the HTTP path configured for a probe type."""
        if endpoint == "chat":
            return self._config.chat_path
        return self._config.responses_path

    @staticmethod
    def _api_base_url(base_url: str) -> str:
        """Ensure outbound OpenAI-compatible requests target a `/v1` API root."""
        parsed = urlsplit(base_url.rstrip("/"))
        if parsed.scheme and parsed.netloc:
            normalized_path = parsed.path.rstrip("/")
            if not normalized_path.endswith("/v1"):
                normalized_path = f"{normalized_path}/v1" if normalized_path else "/v1"
            return urlunsplit((parsed.scheme, parsed.netloc, normalized_path, parsed.query, parsed.fragment))
        trimmed = base_url.rstrip("/")
        if trimmed.endswith("/v1"):
            return trimmed
        return f"{trimmed}/v1"

    def _payload_for(self, endpoint: str, *, model: str, stream: bool) -> dict[str, object]:
        """Build a small OpenAI-compatible request payload."""
        if endpoint == "chat":
            return {
                "model": model,
                "messages": [
                    {"role": "system", "content": self._config.system_prompt},
                    {"role": "user", "content": self._config.user_prompt},
                ],
                "temperature": 0,
                "max_tokens": 16,
                "stream": stream,
            }

        return {
            "model": model,
            "input": self._config.user_prompt,
            "max_output_tokens": 16,
            "stream": stream,
        }


__all__ = ["OpenAIChannelTester"]
