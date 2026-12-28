"""In-memory sliding-window rate limiter and ASGI middleware."""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.error_handlers import build_error_body


@dataclass(frozen=True)
class RateLimitDecision:
    """Result of one rate-limit check."""

    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int = 0


class RateLimiter(Protocol):
    """Rate limiter interface."""

    def check(self, key: str) -> RateLimitDecision:
        """Record an attempt for ``key`` and return the decision."""


class InMemoryRateLimiter:
    """Thread-safe per-key sliding window limiter (single process only)."""

    def __init__(
        self,
        limit_per_minute: int,
        *,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = max(0, int(limit_per_minute))
        self.window_seconds = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> RateLimitDecision:
        """Allow or deny a request for the key within the rolling window."""
        if self.limit <= 0:
            return RateLimitDecision(allowed=True, limit=0, remaining=0)
        now = self._clock()
        cutoff = now - self.window_seconds
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                oldest = hits[0]
                retry_after = max(1, math.ceil(self.window_seconds - (now - oldest)))
                return RateLimitDecision(
                    allowed=False,
                    limit=self.limit,
                    remaining=0,
                    retry_after_seconds=int(retry_after),
                )
            hits.append(now)
            remaining = max(0, self.limit - len(hits))
            if len(self._hits) > 10000:
                stale = [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]
                for stale_key in stale:
                    if stale_key != key:
                        self._hits.pop(stale_key, None)
        return RateLimitDecision(allowed=True, limit=self.limit, remaining=remaining)

    def reset(self) -> None:
        """Clear all recorded hits (used by tests)."""
        with self._lock:
            self._hits.clear()


class RateLimitMiddleware:
    """Apply the configured limiter to API routes only."""

    def __init__(self, app: ASGIApp, *, limiter: RateLimiter, prefix: str) -> None:
        self.app = app
        self.limiter = limiter
        self.prefix = prefix or "/api"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        method = str(scope.get("method", ""))
        path = str(scope.get("path", ""))
        if method == "OPTIONS" or not path.startswith(self.prefix):
            await self.app(scope, receive, send)
            return
        client = scope.get("client")
        client_key = str(client[0]) if client else "unknown"
        decision = self.limiter.check(client_key)
        if not decision.allowed:
            response = JSONResponse(
                status_code=429,
                content=build_error_body(
                    "rate_limit_exceeded",
                    "Too many requests. Try again later.",
                    details={"limit": decision.limit, "window_seconds": 60},
                ),
                headers={"Retry-After": str(max(1, decision.retry_after_seconds))},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
