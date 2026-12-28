"""Chunking tests."""

from __future__ import annotations

import pytest

from app.chunking.chunking_service import ChunkingService
from app.chunking.fixed_size_chunker import FixedSizeChunker
from app.chunking.recursive_chunker import RecursiveChunker
from app.ingestion.models import ParsedDocument, Segment
from app.utils.errors import ParseError


def test_fixed_chunker_overlap_and_step() -> None:
    chunker = FixedSizeChunker(chunk_size=10, chunk_overlap=4)
    text = "abcdefghijklmnopqrstuvwxyz"
    chunks = chunker.split_text(text)
    assert chunks[0] == "abcdefghij"
    assert chunks[1] == "ghijklmnop"
    assert chunks[2] == "mnopqrstuv"
    assert chunks[-1] == "stuvwxyz"
    assert all(len(chunk) <= 10 for chunk in chunks)


def test_chunkers_validate_arguments() -> None:
    with pytest.raises(ValueError):
        FixedSizeChunker(chunk_size=0)
    with pytest.raises(ValueError):
        FixedSizeChunker(chunk_size=10, chunk_overlap=10)
    with pytest.raises(ValueError):
        RecursiveChunker(chunk_size=10, chunk_overlap=-1)
    assert FixedSizeChunker().split_text("   ") == []
    assert RecursiveChunker().split_text("") == []


def test_recursive_chunker_prefers_paragraph_boundaries() -> None:
    chunker = RecursiveChunker(chunk_size=40, chunk_overlap=0)
    text = "First paragraph is short.\n\nSecond paragraph is also quite short."
    chunks = chunker.split_text(text)
    assert len(chunks) == 2
    assert chunks[0] == "First paragraph is short."
    assert chunks[1] == "Second paragraph is also quite short."
    assert all(len(chunk) <= 40 for chunk in chunks)


def test_recursive_chunker_max_length_hard_split() -> None:
    chunker = RecursiveChunker(chunk_size=5, chunk_overlap=0)
    chunks = chunker.split_text("abcdefghijkl")
    assert chunks == ["abcde", "fghij", "kl"]


def test_chunking_service_provenance_and_custom_metadata() -> None:
    document = ParsedDocument(
        content="one two three",
        segments=[
            Segment(text="alpha beta", page_number=1),
            Segment(text="gamma delta", sheet_name="Sheet1", section="S1"),
        ],
        metadata={
            "title": "Report",
            "author": "Ada",
            "category": "finance",
            "nested": {"ignored": True},
        },
    )
    service = ChunkingService(strategy="fixed", chunk_size=100, chunk_overlap=0)
    chunks = service.chunk_document("doc-1", document, "report.pdf", "pdf")
    assert len(chunks) == 2
    first, second = chunks
    assert first.document_id == "doc-1"
    assert first.chunk_index == 0
    assert first.metadata["document_id"] == "doc-1"
    assert first.metadata["source_filename"] == "report.pdf"
    assert first.metadata["file_type"] == "pdf"
    assert first.metadata["title"] == "Report"
    assert first.metadata["author"] == "Ada"
    assert first.metadata["category"] == "finance"
    assert first.metadata["page_number"] == 1
    assert "nested" not in first.metadata
    assert second.metadata["sheet_name"] == "Sheet1"
    assert second.metadata["section"] == "S1"
    assert first.chunk_id != second.chunk_id


def test_chunking_service_rejects_empty_document_and_bad_strategy() -> None:
    service = ChunkingService()
    with pytest.raises(ParseError):
        service.chunk_document(
            "doc",
            ParsedDocument(content="", segments=[Segment(text="   ")]),
            "empty.txt",
            "text",
        )
    with pytest.raises(ValueError):
        ChunkingService(strategy="unknown")


def test_chunking_service_from_settings(settings) -> None:
    service = ChunkingService.from_settings(settings)
    assert service.strategy == "recursive"
    assert service.chunk_size == settings.chunk_size
    assert service.chunk_overlap == settings.chunk_overlap
