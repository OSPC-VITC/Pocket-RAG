"""Recall@K metric."""

from __future__ import annotations

from collections.abc import Iterable, Sequence


def recall_at_k(relevant_ids: Iterable[str], retrieved_ids: Sequence[str], k: int) -> float:
    """Fraction of all relevant items found in the top ``k`` results."""
    if k <= 0:
        raise ValueError("k must be positive")
    relevant = set(relevant_ids)
    if not relevant:
        return 0.0
    found: set[str] = set()
    for chunk_id in retrieved_ids[:k]:
        if chunk_id in relevant:
            found.add(chunk_id)
    return len(found) / len(relevant)
