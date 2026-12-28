"""Evaluation report models."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class QueryEvaluation(BaseModel):
    """Metrics for one query under one retrieval mode."""

    model_config = ConfigDict(extra="forbid")

    query_id: str | None = None
    query: str
    relevant_count: int
    relevance: dict[str, float] = Field(default_factory=dict)
    retrieved_ids: list[str] = Field(default_factory=list)
    metrics: dict[str, dict[str, float]] = Field(default_factory=dict)
    reranked: bool = False
    timings_ms: dict[str, float] = Field(default_factory=dict)


class ModeEvaluation(BaseModel):
    """Aggregated metrics for one retrieval mode."""

    model_config = ConfigDict(extra="forbid")

    mode: str
    reranked: bool = False
    query_count: int
    metrics: dict[str, dict[str, float]] = Field(default_factory=dict)
    queries: list[QueryEvaluation] = Field(default_factory=list)


class EvaluationReport(BaseModel):
    """Comparison of retrieval modes across a labelled dataset."""

    model_config = ConfigDict(extra="forbid")

    dataset_name: str
    k_values: list[int]
    modes: dict[str, ModeEvaluation] = Field(default_factory=dict)
    generated_at: str
    settings: dict[str, Any] = Field(default_factory=dict)
