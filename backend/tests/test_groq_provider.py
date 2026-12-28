"""Groq provider tests using an httpx MockTransport (no network access)."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest

from app.generation.providers.groq_provider import GroqProvider
from app.observability.logging.logger import get_logger
from app.utils.errors import (
    ConfigurationError,
    GenerationAuthError,
    GenerationError,
    GenerationRateLimitError,
)

MESSAGES = [
    {"role": "system", "content": "You are a test system prompt."},
    {"role": "user", "content": "QUESTION: What do pandas eat?"},
]


def _completion(
    content: str = '{"answer": "Pandas eat bamboo."}',
    *,
    finish_reason: str = "stop",
    usage: dict | None = None,
) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "created": 123,
            "model": "test-model",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": finish_reason,
                }
            ],
            "usage": usage if usage is not None else {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        },
    )


def _error(status: int, *, headers: dict[str, str] | None = None, message: str = "provider error") -> httpx.Response:
    return httpx.Response(
        status,
        headers=headers,
        json={"error": {"message": message, "type": "api_error", "code": "test_error"}},
    )


@contextmanager
def _mock_provider(
    handler: Callable[[httpx.Request], httpx.Response],
    **overrides: Any,
) -> Iterator[tuple[GroqProvider, list[dict[str, Any]], list[float]]]:
    captured: list[dict[str, Any]] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        body = request.content.decode("utf-8") if request.content else "{}"
        captured.append(
            {
                "method": request.method,
                "url": str(request.url),
                "headers": dict(request.headers),
                "body": json.loads(body),
            }
        )
        return handler(request)

    sleeps: list[float] = []
    defaults: dict[str, Any] = {
        "api_key": "gsk-test-secret-key",
        "model": "test-model",
        "sleep": sleeps.append,
        "max_retries": 2,
        "retry_backoff_seconds": 0.5,
    }
    defaults.update(overrides)
    with httpx.Client(transport=httpx.MockTransport(wrapped)) as http_client:
        provider = GroqProvider(http_client=http_client, **defaults)
        yield provider, captured, sleeps


def test_success_maps_response_and_sends_json_mode() -> None:
    with _mock_provider(lambda _: _completion()) as (provider, captured, sleeps):
        result = provider.complete(MESSAGES, json_mode=True, temperature=0.2, max_tokens=50)

    assert provider.configured is True
    assert result.content == '{"answer": "Pandas eat bamboo."}'
    assert result.model == "test-model"
    assert result.provider == "groq"
    assert result.usage.model_dump() == {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    assert result.attempts == 1
    assert result.finish_reason == "stop"
    assert result.latency_ms >= 0
    assert sleeps == []
    assert len(captured) == 1
    request = captured[0]
    assert request["method"] == "POST"
    assert request["url"].endswith("/chat/completions")
    body = request["body"]
    assert body["model"] == "test-model"
    assert body["messages"] == MESSAGES
    assert body["temperature"] == 0.2
    assert body["max_tokens"] == 50
    assert body["response_format"] == {"type": "json_object"}
    assert request["headers"]["authorization"] == "Bearer gsk-test-secret-key"


def test_structured_output_and_json_mode_can_disable_response_format() -> None:
    with _mock_provider(lambda _: _completion(), structured_output=False) as (provider, captured, _):
        provider.complete(MESSAGES, json_mode=True)
    assert "response_format" not in captured[0]["body"]

    with _mock_provider(lambda _: _completion(), structured_output=True) as (provider, captured, _):
        provider.complete(MESSAGES, json_mode=False)
    assert "response_format" not in captured[0]["body"]


def test_retries_rate_limit_with_capped_retry_after() -> None:
    responses = iter([_error(429, headers={"retry-after": "999"}), _completion()])
    with _mock_provider(lambda _: next(responses)) as (provider, captured, sleeps):
        result = provider.complete(MESSAGES)

    assert result.attempts == 2
    assert sleeps == [60.0]
    assert len(captured) == 2


def test_retries_rate_limit_using_backoff_without_retry_after_and_succeeds() -> None:
    responses = iter([_error(429), _completion()])
    with _mock_provider(lambda _: next(responses)) as (provider, _, sleeps):
        result = provider.complete(MESSAGES)
    assert result.attempts == 2
    assert sleeps == [0.5]


def test_retries_server_errors_with_exponential_backoff() -> None:
    responses = iter([_error(500), _error(503), _completion()])
    with _mock_provider(lambda _: next(responses)) as (provider, captured, sleeps):
        result = provider.complete(MESSAGES)

    assert result.attempts == 3
    assert len(captured) == 3
    assert sleeps == [0.5, 1.0]


def test_exhausted_rate_limit_raises_rate_limit_error() -> None:
    with _mock_provider(lambda _: _error(429)) as (provider, captured, sleeps):
        with pytest.raises(GenerationRateLimitError) as exc_info:
            provider.complete(MESSAGES)

    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "generation_rate_limited"
    assert len(captured) == 3
    assert len(sleeps) == 2


def test_exhausted_server_error_raises_generation_error() -> None:
    with _mock_provider(lambda _: _error(500)) as (provider, captured, sleeps):
        with pytest.raises(GenerationError) as exc_info:
            provider.complete(MESSAGES)

    assert exc_info.value.status_code == 502
    assert exc_info.value.code == "generation_failed"
    assert "500" in exc_info.value.message
    assert len(captured) == 3
    assert len(sleeps) == 2


@pytest.mark.parametrize("status", [401, 403])
def test_auth_errors_are_mapped_without_retry(status: int) -> None:
    with _mock_provider(lambda _: _error(status)) as (provider, captured, sleeps):
        with pytest.raises(GenerationAuthError) as exc_info:
            provider.complete(MESSAGES)

    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "generation_auth_failed"
    assert len(captured) == 1
    assert sleeps == []


def test_bad_request_is_mapped_without_retry() -> None:
    with _mock_provider(lambda _: _error(400)) as (provider, captured, sleeps):
        with pytest.raises(GenerationError) as exc_info:
            provider.complete(MESSAGES)

    assert exc_info.value.status_code == 502
    assert exc_info.value.code == "generation_failed"
    assert all(not isinstance(exc, GenerationRateLimitError) for exc in [exc_info.value])
    assert len(captured) == 1
    assert sleeps == []


def test_other_client_error_is_mapped() -> None:
    with _mock_provider(lambda _: _error(404), max_retries=5) as (provider, captured, sleeps):
        with pytest.raises(GenerationError) as exc_info:
            provider.complete(MESSAGES)
    assert "404" in exc_info.value.message
    assert len(captured) == 1
    assert sleeps == []


def test_timeout_is_retried_then_succeeds_and_exhaustion_fails() -> None:
    calls = {"count": 0}

    def flaky(_: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            raise httpx.ReadTimeout("timed out")
        return _completion()

    with _mock_provider(flaky) as (provider, _, sleeps):
        result = provider.complete(MESSAGES)
    assert result.attempts == 2
    assert sleeps == [0.5]

    with _mock_provider(lambda _: (_ for _ in ()).throw(httpx.ReadTimeout("timed out"))) as (
        provider,
        captured,
        sleeps,
    ):
        with pytest.raises(GenerationError) as exc_info:
            provider.complete(MESSAGES)
    assert "timed out" in exc_info.value.message.lower()
    assert len(captured) == 3
    assert sleeps == [0.5, 1.0]


def test_connection_error_is_retried_then_succeeds_and_exhaustion_fails() -> None:
    calls = {"count": 0}

    def flaky(_: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            raise httpx.ConnectError("connection refused")
        return _completion()

    with _mock_provider(flaky) as (provider, _, sleeps):
        result = provider.complete(MESSAGES)
    assert result.attempts == 2
    assert sleeps == [0.5]

    with _mock_provider(lambda _: (_ for _ in ()).throw(httpx.ConnectError("connection refused"))) as (
        provider,
        captured,
        sleeps,
    ):
        with pytest.raises(GenerationError) as exc_info:
            provider.complete(MESSAGES)
    assert "connect" in exc_info.value.message.lower()
    assert len(captured) == 3
    assert sleeps == [0.5, 1.0]


def test_malformed_response_is_generation_error() -> None:
    malformed = httpx.Response(200, json={"id": "x", "choices": []})
    with _mock_provider(lambda _: malformed) as (provider, _, _):
        with pytest.raises(GenerationError) as exc_info:
            provider.complete(MESSAGES)
    assert "malformed" in exc_info.value.message.lower()


def test_unexpected_client_exception_is_wrapped() -> None:
    class _BoomCompletions:
        def create(self, **_: Any) -> Any:
            raise RuntimeError("boom")

    class _BoomChat:
        completions = _BoomCompletions()

    class _BoomClient:
        chat = _BoomChat()

    provider = GroqProvider(api_key="", model="test-model", client=_BoomClient(), sleep=lambda _: None)
    with pytest.raises(GenerationError) as exc_info:
        provider.complete(MESSAGES)
    assert "RuntimeError" in exc_info.value.message


def test_missing_key_fails_lazily_with_configuration_error() -> None:
    calls: list[float] = []
    provider = GroqProvider(api_key="", model="test-model", sleep=calls.append)
    assert provider.configured is False
    with pytest.raises(ConfigurationError) as exc_info:
        provider.complete(MESSAGES)
    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "configuration_error"
    assert calls == []

    whitespace = GroqProvider(api_key="   ", model="test-model")
    assert whitespace.configured is False


def test_usage_defaults_and_finish_reason() -> None:
    response = httpx.Response(
        200,
        json={
            "id": "x",
            "object": "chat.completion",
            "created": 1,
            "model": "test-model",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "ok"},
                    "finish_reason": "length",
                }
            ],
        },
    )
    with _mock_provider(lambda _: response) as (provider, _, _):
        result = provider.complete(MESSAGES)
    assert result.content == "ok"
    assert result.finish_reason == "length"
    assert result.usage.model_dump() == {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


def test_retry_after_header_parsing_handles_missing_and_invalid() -> None:
    assert GroqProvider._retry_after_seconds(RuntimeError("no response")) is None
    exc = GenerationError("x")
    assert GroqProvider._retry_after_seconds(exc) is None

    class FakeResponse:
        def __init__(self, value: str) -> None:
            self.headers = {"retry-after": value}

    class FakeHTTPError(Exception):
        def __init__(self, value: str) -> None:
            self.response = FakeResponse(value)

    assert GroqProvider._retry_after_seconds(FakeHTTPError("invalid")) is None
    assert GroqProvider._retry_after_seconds(FakeHTTPError("12.5")) == 12.5


def test_retry_delay_bounds() -> None:
    provider = GroqProvider(api_key="k", model="m", retry_backoff_seconds=0.25)
    assert provider._retry_delay(0) == 0.25
    assert provider._retry_delay(2) == 1.0
    assert provider._retry_delay(0, retry_after=-5) == 0.0
    assert provider._retry_delay(0, retry_after=500) == 60.0


def test_logs_do_not_contain_secret_key_prompt_or_content() -> None:
    secret_key = "gsk-super-secret-value-123"
    prompt_sentinel = "PROMPT_SENTINEL_XYZ"
    answer_sentinel = "ANSWER_SENTINEL_XYZ"
    records: list[logging.LogRecord] = []

    class Collector(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    app_logger = logging.getLogger("app")
    collector = Collector()
    previous_level = app_logger.level
    app_logger.addHandler(collector)
    app_logger.setLevel(logging.DEBUG)
    try:
        with _mock_provider(
            lambda _: _completion(json.dumps({"answer": answer_sentinel})),
            api_key=secret_key,
        ) as (provider, _, _):
            provider.complete(
                [
                    {"role": "system", "content": "system"},
                    {"role": "user", "content": prompt_sentinel},
                ]
            )
    finally:
        app_logger.removeHandler(collector)
        app_logger.setLevel(previous_level)

    assert records
    messages = [record.getMessage() for record in records]
    assert "generation.completed" in messages
    combined = "\n".join(str(record.__dict__) for record in records)
    assert secret_key not in combined
    assert prompt_sentinel not in combined
    assert answer_sentinel not in combined
    assert get_logger("app.generation.providers.groq_provider").name.endswith("groq_provider")
