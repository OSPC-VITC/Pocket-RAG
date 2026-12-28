"""Hybrid retrieval combining semantic and BM25 results with RRF."""

from __future__ import annotations

import time
from typing import Any

from pydantic import BaseModel, Field

from app.retrieval.bm25.bm25_retriever import BM25Retriever
from app.retrieval.fusion.rrf import reciprocal_rank_fusion
from app.retrieval.models import RetrievedChunk
from app.retrieval.semantic.semantic_retriever import SemanticRetriever


class HybridOutcome(BaseModel):
    """Hybrid retrieval results with per-stage timing diagnostics."""

    results: list[RetrievedChunk] = Field(default_factory=list)
    semantic_count: int = 0
    bm25_count: int = 0
    fused_count: int = 0
    timings_ms: dict[str, float] = Field(default_factory=dict)


class HybridRetriever:
    """Run semantic and BM25 retrieval independently and fuse with RRF."""

    def __init__(
        self,
        semantic_retriever: SemanticRetriever,
        bm25_retriever: BM25Retriever,
        *,
        rrf_k: int = 60,
    ) -> None:
        self.semantic_retriever = semantic_retriever
        self.bm25_retriever = bm25_retriever
        self.rrf_k = rrf_k

    def retrieve(
        self,
        query: str,
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
        *,
        semantic_top_k: int | None = None,
        bm25_top_k: int | None = None,
    ) -> HybridOutcome:
        """Retrieve from both methods and fuse the ranked lists."""
        timings: dict[str, float] = {}
        started = time.perf_counter()
        semantic_results = self.semantic_retriever.retrieve(
            query, top_k=semantic_top_k or top_k, filters=filters
        )
        timings["semantic_ms"] = round((time.perf_counter() - started) * 1000, 3)

        started = time.perf_counter()
        bm25_results = self.bm25_retriever.retrieve(query, top_k=bm25_top_k or top_k, filters=filters)
        timings["bm25_ms"] = round((time.perf_counter() - started) * 1000, 3)

        started = time.perf_counter()
        fused = reciprocal_rank_fusion(
            {"semantic": semantic_results, "bm25": bm25_results},
            k=self.rrf_k,
            top_k=top_k,
        )
        timings["fusion_ms"] = round((time.perf_counter() - started) * 1000, 3)
        return HybridOutcome(
            results=fused,
            semantic_count=len(semantic_results),
            bm25_count=len(bm25_results),
            fused_count=len(fused),
            timings_ms=timings,
        )
