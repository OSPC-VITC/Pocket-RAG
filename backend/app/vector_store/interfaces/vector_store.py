"""Common vector store interface and data models."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field

_METADATA_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
FILTER_OPERATORS = {"$in", "$ne", "$gte", "$lte", "$gt", "$lt"}


def _is_scalar(value: Any) -> bool:
    return isinstance(value, (str, int, float, bool))


def normalize_filters(filters: dict[str, Any] | None) -> dict[str, Any] | None:
    """Validate and normalize metadata filters for vector store providers."""
    if not filters:
        return None
    if not isinstance(filters, dict):
        raise ValueError("filters must be an object")
    normalized: dict[str, Any] = {}
    for key, value in filters.items():
        if not isinstance(key, str) or not _METADATA_KEY_RE.match(key):
            raise ValueError(f"invalid metadata filter key: {key!r}")
        if _is_scalar(value):
            normalized[key] = value
        elif isinstance(value, (list, tuple)):
            if not value or not all(_is_scalar(item) for item in value):
                raise ValueError(f"filter list for {key!r} must contain scalar values")
            normalized[key] = list(value)
        elif isinstance(value, dict):
            if not value:
                raise ValueError(f"filter operators for {key!r} cannot be empty")
            operators: dict[str, Any] = {}
            for operator, operand in value.items():
                if operator not in FILTER_OPERATORS:
                    raise ValueError(f"unsupported filter operator {operator!r} for {key!r}")
                if operator == "$in":
                    if not isinstance(operand, (list, tuple)) or not operand or not all(
                        _is_scalar(item) for item in operand
                    ):
                        raise ValueError(f"$in filter for {key!r} requires a non-empty list of scalars")
                    operators[operator] = list(operand)
                elif operator in {"$gte", "$lte", "$gt", "$lt"}:
                    if not isinstance(operand, (int, float)) or isinstance(operand, bool):
                        raise ValueError(f"{operator} filter for {key!r} requires a numeric value")
                    operators[operator] = operand
                else:
                    if not _is_scalar(operand):
                        raise ValueError(f"{operator} filter for {key!r} requires a scalar value")
                    operators[operator] = operand
            normalized[key] = operators
        else:
            raise ValueError(f"unsupported filter value for {key!r}")
    return normalized


class VectorRecord(BaseModel):
    """A stored chunk vector and its payload."""

    model_config = ConfigDict(extra="forbid")

    id: str
    document: str
    embedding: list[float]
    metadata: dict[str, Any] = Field(default_factory=dict)


class VectorSearchResult(BaseModel):
    """A similarity search hit."""

    model_config = ConfigDict(extra="forbid")

    id: str
    document: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    score: float


class VectorStore(ABC):
    """Provider-agnostic vector storage contract."""

    provider_name: ClassVar[str] = "base"

    collection_name: str
    embedding_model: str
    embedding_dimension: int

    @abstractmethod
    def add_documents(self, records: Sequence[VectorRecord]) -> None:
        """Insert or upsert records (duplicate ids replace existing rows)."""

    @abstractmethod
    def search(
        self,
        query_embedding: Sequence[float],
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[VectorSearchResult]:
        """Return the top-k most similar records, optionally filtered by metadata."""

    @abstractmethod
    def delete_documents(
        self,
        ids: Sequence[str] | None = None,
        document_id: str | None = None,
        filters: dict[str, Any] | None = None,
    ) -> int:
        """Delete records by ids, document id, or metadata filters."""

    @abstractmethod
    def get_document(self, chunk_id: str) -> VectorRecord | None:
        """Fetch a single record by chunk id."""

    @abstractmethod
    def get_documents(
        self,
        document_id: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[VectorRecord]:
        """List stored records, optionally restricted to a source document."""

    @abstractmethod
    def collection_exists(self) -> bool:
        """Return whether the configured collection is initialized."""

    @abstractmethod
    def create_collection(self, embedding_model: str, embedding_dimension: int) -> None:
        """Create the collection if missing and validate model/dimension metadata."""

    @abstractmethod
    def health_check(self) -> bool:
        """Return True when the backend is reachable."""

    @abstractmethod
    def count(self) -> int:
        """Return the number of stored records."""

    def ensure_collection(self) -> None:
        """Create the collection if it does not exist and validate metadata."""
        self.create_collection(self.embedding_model, self.embedding_dimension)
