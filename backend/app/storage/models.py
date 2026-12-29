"""Persistent document metadata model."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentRecord(BaseModel):
    """Metadata stored for every ingested document."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    filename: str
    file_type: str
    extension: str
    content_hash: str
    size_bytes: int = Field(ge=0)
    upload_time: str
    updated_at: str
    page_count: int | None = None
    sheet_names: list[str] = Field(default_factory=list)
    chunk_count: int = Field(default=0, ge=0)
    status: str = "indexed"
    metadata: dict[str, Any] = Field(default_factory=dict)
