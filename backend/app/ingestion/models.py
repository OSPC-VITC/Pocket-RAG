"""Ingestion domain models."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.storage.models import DocumentRecord


class Segment(BaseModel):
    """A structural unit of a parsed document (page, sheet, or whole text)."""

    text: str
    page_number: int | None = None
    sheet_name: str | None = None
    section: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ParsedDocument(BaseModel):
    """Normalized output of a document loader."""

    content: str
    segments: list[Segment]
    metadata: dict[str, Any] = Field(default_factory=dict)
    page_count: int | None = None
    sheet_names: list[str] = Field(default_factory=list)
    headings: list[str] = Field(default_factory=list)
    columns: list[str] = Field(default_factory=list)


class ParsingLimits(BaseModel):
    """Resource limits applied while parsing untrusted documents."""

    max_pdf_pages: int = Field(gt=0)
    max_table_rows: int = Field(gt=0)
    max_sheets: int = Field(gt=0)
    max_docx_blocks: int = Field(gt=0)


class ValidatedFile(BaseModel):
    """The result of validating and identifying an uploaded file."""

    filename: str
    extension: str
    file_type: str
    content_hash: str
    size_bytes: int


class IngestionResult(BaseModel):
    """Outcome of ingesting a single document."""

    status: Literal["ingested", "duplicate"]
    document: DocumentRecord
    chunk_count: int
    timings_ms: dict[str, float] = Field(default_factory=dict)


class ReindexResult(BaseModel):
    """Outcome of reindexing an existing document."""

    status: Literal["reindexed"]
    document: DocumentRecord
    chunk_count: int
    timings_ms: dict[str, float] = Field(default_factory=dict)


class DeleteResult(BaseModel):
    """Outcome of deleting a document and its indexes."""

    document_id: str
    deleted_vectors: int
    deleted_bm25_entries: int
    file_deleted: bool
