"""Document ingestion and listing schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.storage.models import DocumentRecord


class ItemError(BaseModel):
    """Per-item error inside a batch response."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    details: dict[str, Any] | None = None


class BatchIngestItem(BaseModel):
    """Outcome of ingesting one file in a batch."""

    model_config = ConfigDict(extra="forbid")

    filename: str
    status: Literal["ingested", "duplicate", "failed"]
    document_id: str | None = None
    chunk_count: int | None = None
    timings_ms: dict[str, float] = Field(default_factory=dict)
    error: ItemError | None = None


class BatchIngestResponse(BaseModel):
    """Aggregate batch ingestion response; failed files do not abort the batch."""

    model_config = ConfigDict(extra="forbid")

    total: int
    ingested: int
    duplicates: int
    failed: int
    items: list[BatchIngestItem] = Field(default_factory=list)


class DocumentListResponse(BaseModel):
    """Paginated document listing."""

    model_config = ConfigDict(extra="forbid")

    items: list[DocumentRecord] = Field(default_factory=list)
    total: int
    limit: int
    offset: int
