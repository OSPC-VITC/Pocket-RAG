"""Mean reciprocal rank helper."""

from __future__ import annotations

from collections.abc import Iterable, Sequence


def reciprocal_rank(
    relevant_ids: Iterable[str],
    retrieved_ids: Sequence[str],
    k: int | None = None,
) -> float:
    """Reciprocal rank of the first relevant item within the first ``k`` results."""
    if k is not None and k <= 0:
        raise ValueError("k must be positive")
    relevant = set(relevant_ids)
    limit = len(retrieved_ids) if k is None else k
    seen: set[str] = set()
    for rank, chunk_id in enumerate(retrieved_ids[:limit], start=1):
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        if chunk_id in relevant:
            return 1.0 / rank
    return 0.0
