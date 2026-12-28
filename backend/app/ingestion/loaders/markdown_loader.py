"""Markdown loader preserving headings and structural text."""

from __future__ import annotations

import re

from app.ingestion.loaders.base import BaseLoader
from app.ingestion.loaders.common import decode_text_bytes, title_from_filename
from app.ingestion.models import ParsedDocument, ParsingLimits, Segment
from app.utils.errors import ParseError

_HEADING_PATTERN = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$", re.MULTILINE)


class MarkdownLoader(BaseLoader):
    """Load Markdown documents and extract their heading outline."""

    file_type = "markdown"

    def parse(self, data: bytes, filename: str, limits: ParsingLimits) -> ParsedDocument:
        try:
            text, encoding = decode_text_bytes(data)
        except Exception as exc:
            raise ParseError(f"Failed to decode Markdown document: {type(exc).__name__}") from exc
        if not text.strip():
            raise ParseError("Markdown document contains no content.")

        headings = [match.group(2).strip() for match in _HEADING_PATTERN.finditer(text)]
        title = headings[0] if headings else title_from_filename(filename)
        metadata = {
            "title": title,
            "encoding": encoding,
            "headings": headings,
            "heading_count": len(headings),
        }
        return ParsedDocument(
            content=text,
            segments=[Segment(text=text)],
            metadata=metadata,
            headings=headings,
        )
