"""Retrieval, chat and evaluation request schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.evaluation.datasets.models import EvaluationDataset
from app.vector_store.interfaces.vector_store import normalize_filters

RetrievalMode = Literal["hybrid", "semantic", "bm25"]
EvaluationMode = Literal["semantic", "bm25", "hybrid", "hybrid_reranked"]


def _validated_filters(value: dict[str, Any] | None) -> dict[str, Any] | None:
    try:
        return normalize_filters(value)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc


class RetrieveRequest(BaseModel):
    """Direct retrieval request without generation."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=100_000)
    mode: RetrievalMode = "hybrid"
    top_k: int | None = Field(default=None, ge=1, le=200)
    filters: dict[str, Any] | None = None
    rerank: bool | None = None

    @field_validator("filters")
    @classmethod
    def _validate_filters(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return _validated_filters(value)


class ChatRequest(BaseModel):
    """Stateless retrieval-augmented chat request (no conversation history)."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=100_000)
    mode: RetrievalMode = "hybrid"
    top_k: int | None = Field(default=None, ge=1, le=200)
    filters: dict[str, Any] | None = None
    rerank: bool | None = None
    max_context_tokens: int | None = Field(default=None, ge=1, le=100_000)

    @field_validator("filters")
    @classmethod
    def _validate_filters(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return _validated_filters(value)


class EvaluateRequest(BaseModel):
    """Retrieval evaluation request with inline or configured dataset."""

    model_config = ConfigDict(extra="forbid")

    dataset: EvaluationDataset | None = None
    k_values: list[int] | None = Field(default=None, max_length=10)
    modes: list[EvaluationMode] | None = Field(default=None, max_length=4)

    @field_validator("k_values")
    @classmethod
    def _validate_k_values(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("k_values cannot be empty")
        for item in value:
            if isinstance(item, bool) or item < 1 or item > 200:
                raise ValueError("each k value must be between 1 and 200")
        return value
