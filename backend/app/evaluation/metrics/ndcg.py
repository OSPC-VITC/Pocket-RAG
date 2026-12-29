"""Normalized Discounted Cumulative Gain (NDCG@K) with graded relevance."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence


def _dcg(gains: Sequence[float]) -> float:
    total = 0.0
    for index, gain in enumerate(gains):
        if gain <= 0:
            continue
        total += (2.0**gain - 1.0) / math.log2(index + 2)
    return total


def ndcg_at_k(
    relevance: Mapping[str, float] | Sequence[str],
    retrieved_ids: Sequence[str],
    k: int,
) -> float:
    """NDCG@K over graded relevance grades (binary by default).

    ``relevance`` may be a mapping of chunk id to a non-negative grade or a
    sequence of relevant ids (grade 1.0).
    """
    if k <= 0:
        raise ValueError("k must be positive")
    if isinstance(relevance, Mapping):
        grades = {str(key): float(value) for key, value in relevance.items()}
    else:
        grades = {str(item): 1.0 for item in relevance}
    if any(grade < 0 for grade in grades.values()):
        raise ValueError("relevance grades must be non-negative")

    seen: set[str] = set()
    gains: list[float] = []
    for chunk_id in retrieved_ids[:k]:
        if chunk_id in seen:
            gains.append(0.0)
            continue
        seen.add(chunk_id)
        gains.append(grades.get(chunk_id, 0.0))

    ideal_grades = sorted((grade for grade in grades.values() if grade > 0), reverse=True)[:k]
    ideal = _dcg(ideal_grades)
    if ideal <= 0:
        return 0.0
    return _dcg(gains) / ideal
