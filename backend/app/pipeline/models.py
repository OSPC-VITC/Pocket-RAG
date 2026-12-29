"""Domain models returned by the RAG chat pipeline."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.retrieval.models import RetrievedChunk


class Citation(BaseModel):
    """A context chunk cited by the generated answer."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    document_id: str
    filename: str
    title: str | None = None
    page_number: int | None = None
    sheet_name: str | None = None
    section: str | None = None
    snippet: str


class ChatResult(BaseModel):
    """Stateless answer payload with citations, sources and diagnostics."""

    model_config = ConfigDict(extra="forbid")

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    sources: list[RetrievedChunk] = Field(default_factory=list)
    insufficient_context: bool = False
    grounded: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)
