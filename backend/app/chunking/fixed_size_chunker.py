"""Fixed-size sliding-window chunker."""

from __future__ import annotations


class FixedSizeChunker:
    """Split text into fixed-size character windows with configurable overlap."""

    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 150) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if chunk_overlap < 0:
            raise ValueError("chunk_overlap cannot be negative")
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split_text(self, text: str) -> list[str]:
        """Split text into overlapping fixed-size chunks."""
        stripped = text.strip()
        if not stripped:
            return []
        step = self.chunk_size - self.chunk_overlap
        chunks: list[str] = []
        start = 0
        length = len(stripped)
        while start < length:
            window = stripped[start : start + self.chunk_size].strip()
            if window:
                chunks.append(window)
            if start + self.chunk_size >= length:
                break
            start += step
        return chunks
