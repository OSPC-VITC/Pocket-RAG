"""Groq chat-completions provider with explicit retry handling."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import Any

from app.generation.models import LLMCompletion, TokenUsage
from app.generation.providers.base import LLMProvider
from app.observability.logging.logger import get_logger
from app.utils.errors import (
    ConfigurationError,
    GenerationAuthError,
    GenerationError,
    GenerationRateLimitError,
)

logger = get_logger(__name__)

MAX_RETRY_AFTER_SECONDS = 60.0


class GroqProvider(LLMProvider):
    """Groq provider that validates its key lazily and retries transient failures.

    ``http_client`` and ``sleep`` are injectable so tests can simulate API
    responses and retries without network access.
    """

    provider_name = "groq"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        temperature: float = 0.1,
        max_tokens: int = 1024,
        timeout: float = 30.0,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.5,
        structured_output: bool = True,
        http_client: Any | None = None,
        sleep: Callable[[float], None] = time.sleep,
        client: Any | None = None,
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries must be zero or positive")
        self._api_key = api_key or ""
        self._model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff_seconds = max(0.0, retry_backoff_seconds)
        self.structured_output = structured_output
        self._http_client = http_client
        self._sleep = sleep
        self._client = client
        self._owns_client = client is None and http_client is None

    @property
    def model_name(self) -> str:
        """Configured Groq model identifier."""
        return self._model

    @property
    def configured(self) -> bool:
        """Whether an API key is present (the key value is never exposed)."""
        return bool(self._api_key.strip())

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self._api_key.strip():
            raise ConfigurationError(
                "GROQ_API_KEY is not configured. Set it in backend/.env to enable answer generation."
            )
        try:
            from groq import Groq
        except Exception as exc:  # pragma: no cover - dependency is pinned
            raise GenerationError("The groq package is not installed.") from exc
        client_kwargs: dict[str, Any] = {
            "api_key": self._api_key,
            "timeout": self.timeout,
            "max_retries": 0,
        }
        if self._http_client is not None:
            client_kwargs["http_client"] = self._http_client
        try:
            self._client = Groq(**client_kwargs)
        except Exception as exc:
            raise ConfigurationError("Failed to initialize the Groq client.") from exc
        return self._client

    def _retry_delay(self, attempt: int, *, retry_after: float | None = None) -> float:
        if retry_after is not None:
            return min(max(0.0, retry_after), MAX_RETRY_AFTER_SECONDS)
        return self.retry_backoff_seconds * (2**attempt)

    @staticmethod
    def _retry_after_seconds(exc: Exception) -> float | None:
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", None)
        if headers is None:
            return None
        raw = headers.get("retry-after")
        if raw is None:
            return None
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None

    def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        json_mode: bool = True,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMCompletion:
        """Call Groq chat completions with bounded retries on transient errors."""
        client = self._get_client()

        try:
            from groq import (
                APIConnectionError,
                APIStatusError,
                APITimeoutError,
                AuthenticationError,
                BadRequestError,
                PermissionDeniedError,
                RateLimitError,
            )
        except Exception as exc:  # pragma: no cover - dependency is pinned
            raise GenerationError("The groq package is not installed.") from exc

        request_kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": [dict(message) for message in messages],
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": self.max_tokens if max_tokens is None else max_tokens,
        }
        if json_mode and self.structured_output:
            request_kwargs["response_format"] = {"type": "json_object"}

        started = time.perf_counter()
        attempts = 0
        while True:
            attempts += 1
            try:
                response = client.chat.completions.create(**request_kwargs)
                break
            except (AuthenticationError, PermissionDeniedError) as exc:
                logger.warning(
                    "generation.provider_auth_failed",
                    extra={"provider": self.provider_name, "model_name": self._model, "attempts": attempts},
                )
                raise GenerationAuthError(
                    "The configured GROQ_API_KEY was rejected by the provider."
                ) from exc
            except RateLimitError as exc:
                if attempts > self.max_retries:
                    logger.warning(
                        "generation.rate_limited",
                        extra={"provider": self.provider_name, "model_name": self._model, "attempts": attempts},
                    )
                    raise GenerationRateLimitError(
                        "The LLM provider rate limit was reached. Try again later."
                    ) from exc
                delay = self._retry_delay(attempts - 1, retry_after=self._retry_after_seconds(exc))
                logger.info(
                    "generation.retry",
                    extra={
                        "provider": self.provider_name,
                        "reason": "rate_limited",
                        "attempt": attempts,
                        "delay_seconds": delay,
                    },
                )
                self._sleep(delay)
            except APITimeoutError as exc:
                if attempts > self.max_retries:
                    raise GenerationError("The LLM provider request timed out.") from exc
                delay = self._retry_delay(attempts - 1)
                logger.info(
                    "generation.retry",
                    extra={
                        "provider": self.provider_name,
                        "reason": "timeout",
                        "attempt": attempts,
                        "delay_seconds": delay,
                    },
                )
                self._sleep(delay)
            except APIConnectionError as exc:
                if attempts > self.max_retries:
                    raise GenerationError("Could not connect to the LLM provider.") from exc
                delay = self._retry_delay(attempts - 1)
                logger.info(
                    "generation.retry",
                    extra={
                        "provider": self.provider_name,
                        "reason": "connection",
                        "attempt": attempts,
                        "delay_seconds": delay,
                    },
                )
                self._sleep(delay)
            except BadRequestError as exc:
                logger.warning(
                    "generation.provider_error",
                    extra={
                        "provider": self.provider_name,
                        "model_name": self._model,
                        "status_code": int(getattr(exc, "status_code", 400) or 400),
                        "attempts": attempts,
                    },
                )
                raise GenerationError("The LLM provider rejected the generation request.") from exc
            except APIStatusError as exc:
                status_code = int(getattr(exc, "status_code", 0) or 0)
                if status_code >= 500 and attempts <= self.max_retries:
                    delay = self._retry_delay(attempts - 1, retry_after=self._retry_after_seconds(exc))
                    logger.info(
                        "generation.retry",
                        extra={
                            "provider": self.provider_name,
                            "reason": "server_error",
                            "status_code": status_code,
                            "attempt": attempts,
                            "delay_seconds": delay,
                        },
                    )
                    self._sleep(delay)
                    continue
                logger.warning(
                    "generation.provider_error",
                    extra={
                        "provider": self.provider_name,
                        "model_name": self._model,
                        "status_code": status_code,
                        "attempts": attempts,
                    },
                )
                raise GenerationError(
                    f"The LLM provider returned an error (status {status_code})."
                ) from exc
            except GenerationError:
                raise
            except Exception as exc:
                logger.warning(
                    "generation.provider_error",
                    extra={
                        "provider": self.provider_name,
                        "model_name": self._model,
                        "error_type": type(exc).__name__,
                        "attempts": attempts,
                    },
                )
                raise GenerationError(f"The LLM provider call failed: {type(exc).__name__}.") from exc

        latency_ms = round((time.perf_counter() - started) * 1000, 3)
        try:
            choices = response.choices or []
            choice = choices[0]
            content = choice.message.content or ""
            finish_reason = getattr(choice, "finish_reason", None)
        except Exception as exc:
            raise GenerationError("The LLM provider returned a malformed response.") from exc

        usage_obj = getattr(response, "usage", None)
        prompt_tokens = int(getattr(usage_obj, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage_obj, "completion_tokens", 0) or 0)
        total_tokens = int(getattr(usage_obj, "total_tokens", 0) or (prompt_tokens + completion_tokens))
        usage = TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )
        logger.info(
            "generation.completed",
            extra={
                "provider": self.provider_name,
                "model_name": self._model,
                "attempts": attempts,
                "latency_ms": latency_ms,
                "prompt_tokens": usage.prompt_tokens,
                "completion_tokens": usage.completion_tokens,
                "total_tokens": usage.total_tokens,
                "finish_reason": finish_reason,
            },
        )
        return LLMCompletion(
            content=content,
            model=self._model,
            provider=self.provider_name,
            usage=usage,
            latency_ms=latency_ms,
            attempts=attempts,
            finish_reason=finish_reason,
        )

    def close(self) -> None:
        """Close the SDK client when this provider created it."""
        if self._client is not None and self._owns_client:
            close = getattr(self._client, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
        self._client = None
