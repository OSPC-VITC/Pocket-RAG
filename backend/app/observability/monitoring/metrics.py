"""In-process observability metrics.

The registry is telemetry only; it never stores documents, queries or
conversation state. Multi-instance deployments should scrape/aggregate these
counters or replace this with a shared metrics backend.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Any


def _key(name: str, labels: dict[str, Any] | None) -> tuple[str, tuple[tuple[str, str], ...]]:
    items = tuple(sorted((str(k), str(v)) for k, v in (labels or {}).items()))
    return name, items


class MetricsRegistry:
    """Thread-safe counters and latency summaries."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)
        self._histograms: dict[tuple[str, tuple[tuple[str, str], ...]], dict[str, float]] = {}

    def increment(self, name: str, value: float = 1.0, **labels: Any) -> None:
        """Increment a counter."""
        with self._lock:
            self._counters[_key(name, labels)] += value

    def observe(self, name: str, value: float, **labels: Any) -> None:
        """Record a numeric observation (for example a latency in milliseconds)."""
        key = _key(name, labels)
        with self._lock:
            stats = self._histograms.get(key)
            if stats is None:
                stats = {"count": 0.0, "sum": 0.0, "min": value, "max": value}
                self._histograms[key] = stats
            stats["count"] += 1
            stats["sum"] += value
            stats["min"] = min(stats["min"], value)
            stats["max"] = max(stats["max"], value)

    def snapshot(self) -> dict[str, Any]:
        """Return a serializable copy of all metrics."""
        with self._lock:
            counters = {
                name: {"labels": dict(labels), "value": value}
                for (name, labels), value in self._counters.items()
            }
            histograms: dict[str, list[dict[str, Any]]] = {}
            for (name, labels), stats in self._histograms.items():
                entry = {
                    "labels": dict(labels),
                    "count": stats["count"],
                    "avg": (stats["sum"] / stats["count"]) if stats["count"] else 0.0,
                    "min": stats["min"],
                    "max": stats["max"],
                }
                histograms.setdefault(name, []).append(entry)
            return {"counters": counters, "histograms": histograms}

    def reset(self) -> None:
        """Clear all metrics (mainly useful in tests)."""
        with self._lock:
            self._counters.clear()
            self._histograms.clear()
