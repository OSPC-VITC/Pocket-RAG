"""Precision@K metric."""

from __future__ import annotations

from collections.abc import Iterable, Sequence


def precision_at_k(relevant_ids: Iterable[str], retrieved_ids: Sequence[str], k: int) -> float:
    """Fraction of the top ``k`` slots that contain unique relevant items."""
    if k <= 0:
        raise ValueError("k must be positive")
    relevant = set(relevant_ids)
    hits = 0
    seen: set[str] = set()
    for chunk_id in retrieved_ids[:k]:
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        if chunk_id in relevant:
            hits += 1
    return hits / k
