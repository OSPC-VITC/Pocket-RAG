"""Reciprocal Rank Fusion (RRF)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.retrieval.models import RetrievedChunk


def reciprocal_rank_fusion(
    ranked_lists: Mapping[str, Sequence[RetrievedChunk]],
    *,
    k: int = 60,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    """Fuse ranked result lists using RRF while preserving original scores and ranks.

    ``score = sum(1 / (k + rank))`` across each source list, with 1-based ranks.
    Chunk ids present in multiple lists are merged and deduplicated.
    """
    if k <= 0:
        raise ValueError("RRF k must be positive")
    merged: dict[str, RetrievedChunk] = {}
    rrf_scores: dict[str, float] = {}

    for source, results in ranked_lists.items():
        seen_in_list: set[str] = set()
        for rank, item in enumerate(results, start=1):
            if item.chunk_id in seen_in_list:
                continue
            seen_in_list.add(item.chunk_id)
            contribution = 1.0 / (k + rank)
            rrf_scores[item.chunk_id] = rrf_scores.get(item.chunk_id, 0.0) + contribution

            existing = merged.get(item.chunk_id)
            if existing is None:
                chunk = item.model_copy(deep=True)
                chunk.scores = dict(item.scores)
                if source not in chunk.scores:
                    chunk.scores[source] = item.score
                chunk.ranks = dict(item.ranks)
                chunk.ranks[source] = item.ranks.get(source, rank)
                merged[item.chunk_id] = chunk
            else:
                if not existing.text and item.text:
                    existing.text = item.text
                for key, value in item.metadata.items():
                    existing.metadata.setdefault(key, value)
                if not existing.document_id and item.document_id:
                    existing.document_id = item.document_id
                for key, value in item.scores.items():
                    existing.scores.setdefault(key, value)
                existing.ranks.setdefault(source, rank)
                if existing.semantic_score is None and item.semantic_score is not None:
                    existing.semantic_score = item.semantic_score
                if existing.bm25_score is None and item.bm25_score is not None:
                    existing.bm25_score = item.bm25_score

    ordered = sorted(merged.values(), key=lambda chunk: (-rrf_scores[chunk.chunk_id], chunk.chunk_id))
    if top_k is not None:
        ordered = ordered[: max(0, top_k)]
    fused: list[RetrievedChunk] = []
    for rank, chunk in enumerate(ordered, start=1):
        rrf_score = rrf_scores[chunk.chunk_id]
        updated = chunk.model_copy(deep=True)
        updated.rrf_score = rrf_score
        updated.score = rrf_score
        updated.source = "hybrid"
        updated.scores["rrf"] = rrf_score
        updated.ranks["rrf"] = rank
        if updated.semantic_score is None and "semantic" in updated.scores:
            updated.semantic_score = updated.scores["semantic"]
        if updated.bm25_score is None and "bm25" in updated.scores:
            updated.bm25_score = updated.scores["bm25"]
        fused.append(updated)
    return fused
