"""Lightweight in-request tracing without external dependencies."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from app.utils.identifiers import new_request_id


@dataclass
class Span:
    """A timed unit of work inside a request trace."""

    name: str
    duration_ms: float
    attributes: dict[str, Any] = field(default_factory=dict)


class Trace:
    """Collect timing spans for one stateless request."""

    def __init__(self, name: str, trace_id: str | None = None) -> None:
        self.name = name
        self.trace_id = trace_id or new_request_id()
        self.spans: list[Span] = []
        self._started = time.perf_counter()

    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[dict[str, Any]]:
        """Time a block of work and attach optional attributes to the span."""
        started = time.perf_counter()
        extra: dict[str, Any] = {}
        try:
            yield extra
        finally:
            merged = {**attributes, **extra}
            self.spans.append(
                Span(
                    name=name,
                    duration_ms=round((time.perf_counter() - started) * 1000, 3),
                    attributes=merged,
                )
            )

    @property
    def duration_ms(self) -> float:
        """Total elapsed trace time in milliseconds."""
        return round((time.perf_counter() - self._started) * 1000, 3)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the trace for API metadata and structured logs."""
        return {
            "trace_id": self.trace_id,
            "name": self.name,
            "duration_ms": self.duration_ms,
            "spans": [
                {"name": span.name, "duration_ms": span.duration_ms, "attributes": span.attributes}
                for span in self.spans
            ],
        }
