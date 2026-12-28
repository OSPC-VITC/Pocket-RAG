"""Evaluation dataset schemas."""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.vector_store.interfaces.vector_store import normalize_filters


class EvaluationQuery(BaseModel):
    """A labelled query and the chunk ids considered relevant."""

    model_config = ConfigDict(extra="forbid")

    query_id: str | None = None
    query: str = Field(min_length=1)
    relevant_chunk_ids: list[str] | None = None
    relevant: dict[str, float] | None = None
    filters: dict[str, Any] | None = None

    @field_validator("query")
    @classmethod
    def _validate_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("query cannot be blank")
        return cleaned

    @field_validator("query_id")
    @classmethod
    def _validate_query_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("query_id cannot be blank")
        return cleaned

    @field_validator("relevant_chunk_ids")
    @classmethod
    def _validate_relevant_ids(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned: list[str] = []
        for item in value:
            chunk_id = str(item).strip()
            if not chunk_id:
                raise ValueError("relevant_chunk_ids cannot contain blank ids")
            if chunk_id not in cleaned:
                cleaned.append(chunk_id)
        if not cleaned:
            raise ValueError("relevant_chunk_ids cannot be empty")
        return cleaned

    @field_validator("relevant")
    @classmethod
    def _validate_relevant_grades(cls, value: dict[str, float] | None) -> dict[str, float] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("relevant cannot be empty")
        cleaned: dict[str, float] = {}
        for key, grade in value.items():
            chunk_id = str(key).strip()
            if not chunk_id:
                raise ValueError("relevant keys cannot be blank")
            try:
                numeric = float(grade)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"relevance grade for {chunk_id!r} must be numeric") from exc
            if not math.isfinite(numeric) or numeric < 0:
                raise ValueError(f"relevance grade for {chunk_id!r} must be finite and non-negative")
            cleaned[chunk_id] = numeric
        if not any(grade > 0 for grade in cleaned.values()):
            raise ValueError("relevant must contain at least one grade greater than zero")
        return cleaned

    @field_validator("filters")
    @classmethod
    def _validate_filters(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        try:
            return normalize_filters(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

    @model_validator(mode="after")
    def _validate_relevance(self) -> EvaluationQuery:
        if not self.relevant_chunk_ids and not self.relevant:
            raise ValueError("each query requires relevant_chunk_ids or relevant grades")
        return self

    @property
    def relevance_map(self) -> dict[str, float]:
        """Combined binary/graded relevance mapping."""
        mapping: dict[str, float] = {}
        for chunk_id in self.relevant_chunk_ids or []:
            mapping[chunk_id] = 1.0
        for chunk_id, grade in (self.relevant or {}).items():
            mapping[chunk_id] = float(grade)
        return mapping


class EvaluationDataset(BaseModel):
    """A named collection of labelled evaluation queries."""

    model_config = ConfigDict(extra="forbid")

    name: str = "evaluation"
    description: str | None = None
    version: str | None = None
    queries: list[EvaluationQuery] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("dataset name cannot be blank")
        return cleaned

    @model_validator(mode="after")
    def _validate_unique_ids(self) -> EvaluationDataset:
        seen: set[str] = set()
        for query in self.queries:
            if query.query_id is None:
                continue
            if query.query_id in seen:
                raise ValueError(f"duplicate query_id: {query.query_id}")
            seen.add(query.query_id)
        return self
