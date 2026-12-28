"""Persistent BM25 index interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from app.retrieval.models import RetrievedChunk


class BM25Document(BaseModel):
    """A chunk stored in the lexical index."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    document_id: str
    text: str
    metadata: dict = Field(default_factory=dict)


class BM25Index(ABC):
    """Replaceable persistent BM25 index contract."""

    @abstractmethod
    def add_documents(self, documents: Sequence[BM25Document]) -> None:
        """Upsert documents into the persistent index."""

    @abstractmethod
    def delete_documents(
        self,
        ids: Sequence[str] | None = None,
        document_id: str | None = None,
        filters: dict | None = None,
    ) -> int:
        """Remove documents and persist the change."""

    @abstractmethod
    def search(self, query: str, top_k: int = 10, filters: dict | None = None) -> list[RetrievedChunk]:
        """Search the index and return ranked results."""

    @abstractmethod
    def rebuild(self, documents: Sequence[BM25Document]) -> None:
        """Replace the whole persistent corpus with ``documents``."""

    @abstractmethod
    def get_documents(self, document_id: str | None = None) -> list[BM25Document]:
        """Return documents, optionally filtered by source document."""

    @abstractmethod
    def count(self) -> int:
        """Return the number of indexed documents."""

    @abstractmethod
    def health_check(self) -> bool:
        """Return whether the persistent index is readable and writable."""
