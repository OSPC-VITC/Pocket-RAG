"""Recursive character-based chunker preserving structural boundaries."""

from __future__ import annotations

DEFAULT_SEPARATORS: tuple[str, ...] = ("\n\n", "\n", ". ", " ", "")


class RecursiveChunker:
    """Split text on progressively finer separators with a character overlap."""

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 150,
        separators: tuple[str, ...] | None = None,
    ) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if chunk_overlap < 0:
            raise ValueError("chunk_overlap cannot be negative")
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = tuple(separators) if separators is not None else DEFAULT_SEPARATORS

    def split_text(self, text: str) -> list[str]:
        """Split text into overlapping chunks no longer than ``chunk_size``."""
        stripped = text.strip()
        if not stripped:
            return []
        if len(stripped) <= self.chunk_size:
            return [stripped]
        pieces = self._split_recursive(stripped, self.separators)
        return self._merge_pieces(pieces)

    def _split_recursive(self, text: str, separators: tuple[str, ...]) -> list[str]:
        if len(text) <= self.chunk_size:
            return [text]
        if not separators:
            return self._hard_split(text)
        separator = separators[0]
        remaining = separators[1:]
        if separator == "" or separator not in text:
            return self._split_recursive(text, remaining)
        raw_parts = text.split(separator)
        pieces: list[str] = []
        for index, part in enumerate(raw_parts):
            if not part:
                continue
            piece = part + separator if index < len(raw_parts) - 1 else part
            if len(piece) > self.chunk_size:
                pieces.extend(self._split_recursive(piece, remaining))
            else:
                pieces.append(piece)
        return pieces

    def _hard_split(self, text: str) -> list[str]:
        return [text[i : i + self.chunk_size] for i in range(0, len(text), self.chunk_size)]

    def _overlap_tail(self, text: str, limit: int) -> str:
        if limit <= 0 or not text:
            return ""
        tail = text[-limit:]
        if len(text) > limit:
            for index, char in enumerate(tail):
                if char.isspace():
                    candidate = tail[index + 1 :]
                    if candidate.strip():
                        return candidate
        return tail

    def _merge_pieces(self, pieces: list[str]) -> list[str]:
        chunks: list[str] = []
        current = ""
        for piece in pieces:
            if not piece.strip():
                continue
            if len(current) + len(piece) <= self.chunk_size:
                current += piece
                continue
            if current.strip():
                chunks.append(current.strip())
            room = self.chunk_size - len(piece)
            if self.chunk_overlap > 0 and room > 0:
                overlap = self._overlap_tail(current, min(self.chunk_overlap, room))
                current = overlap + piece
            else:
                current = piece
        if current.strip():
            chunks.append(current.strip())
        return [chunk for chunk in chunks if chunk]
