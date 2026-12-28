"""Plain text loader."""

from __future__ import annotations

from app.ingestion.loaders.base import BaseLoader
from app.ingestion.loaders.common import decode_text_bytes, title_from_filename
from app.ingestion.models import ParsedDocument, ParsingLimits, Segment
from app.utils.errors import ParseError


class TextLoader(BaseLoader):
    """Load UTF-8/UTF-16/legacy-encoded plain text documents."""

    file_type = "text"

    def parse(self, data: bytes, filename: str, limits: ParsingLimits) -> ParsedDocument:
        try:
            text, encoding = decode_text_bytes(data)
        except Exception as exc:
            raise ParseError(f"Failed to decode text document: {type(exc).__name__}") from exc
        if not text.strip():
            raise ParseError("Text document contains no content.")
        metadata = {
            "title": title_from_filename(filename),
            "encoding": encoding,
        }
        return ParsedDocument(
            content=text,
            segments=[Segment(text=text)],
            metadata=metadata,
        )
