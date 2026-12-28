"""Chunking service that applies a configured strategy with provenance metadata."""

from __future__ import annotations

from typing import Any

from app.chunking.fixed_size_chunker import FixedSizeChunker
from app.chunking.models import Chunk
from app.chunking.recursive_chunker import RecursiveChunker
from app.config import Settings
from app.ingestion.models import ParsedDocument
from app.utils.errors import ParseError
from app.utils.identifiers import new_chunk_id
from app.utils.serialization import scalar_metadata


class ChunkingService:
    """Turn a normalized document into chunks carrying document provenance."""

    def __init__(self, strategy: str = "recursive", chunk_size: int = 1000, chunk_overlap: int = 150) -> None:
        self.strategy = strategy.lower()
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        if self.strategy == "recursive":
            self._chunker: RecursiveChunker | FixedSizeChunker = RecursiveChunker(chunk_size, chunk_overlap)
        elif self.strategy == "fixed":
            self._chunker = FixedSizeChunker(chunk_size, chunk_overlap)
        else:
            raise ValueError("strategy must be 'recursive' or 'fixed'")

    @classmethod
    def from_settings(cls, settings: Settings) -> ChunkingService:
        """Build a chunking service from application settings."""
        return cls(
            strategy=settings.chunking_strategy,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )

    def chunk_document(
        self,
        document_id: str,
        document: ParsedDocument,
        source_filename: str,
        file_type: str,
    ) -> list[Chunk]:
        """Chunk all segments of a document while preserving page/sheet metadata."""
        chunks: list[Chunk] = []
        # Flatten scalar document metadata so custom fields (author, category,
        # ...) are available both to vector-store filters and to the LLM.
        base_metadata: dict[str, Any] = scalar_metadata(document.metadata)
        base_metadata.update(
            {
                "document_id": document_id,
                "source_filename": source_filename,
                "file_type": file_type,
                "title": str(document.metadata.get("title") or source_filename),
            }
        )
        for segment in document.segments:
            for piece in self._chunker.split_text(segment.text):
                index = len(chunks)
                metadata = dict(base_metadata)
                metadata["chunk_index"] = index
                if segment.page_number is not None:
                    metadata["page_number"] = segment.page_number
                if segment.sheet_name is not None:
                    metadata["sheet_name"] = segment.sheet_name
                if segment.section is not None:
                    metadata["section"] = segment.section
                chunk = Chunk(
                    chunk_id=new_chunk_id(document_id, index, piece),
                    document_id=document_id,
                    chunk_index=index,
                    text=piece,
                    metadata=metadata,
                )
                chunks.append(chunk)
        if not chunks:
            raise ParseError("Chunking produced no chunks from the document.")
        return chunks
