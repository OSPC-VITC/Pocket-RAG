"""Retrieval domain models shared by semantic, BM25 and hybrid retrieval."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RetrievedChunk(BaseModel):
    """A retrieved chunk with provenance and all scores collected so far."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    document_id: str
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    score: float = 0.0
    source: str = "hybrid"
    semantic_score: float | None = None
    bm25_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    ranks: dict[str, int] = Field(default_factory=dict)
    scores: dict[str, float] = Field(default_factory=dict)


class RetrievalOutcome(BaseModel):
    """Result of a retrieval request including timing and diagnostics."""

    query: str
    mode: str
    results: list[RetrievedChunk] = Field(default_factory=list)
    reranked: bool = False
    rerank_model: str | None = None
    rerank_error: str | None = None
    counts: dict[str, int] = Field(default_factory=dict)
    timings_ms: dict[str, float] = Field(default_factory=dict)
