"""PDF document loader backed by PyMuPDF."""

from __future__ import annotations

from typing import Any

from app.ingestion.loaders.base import BaseLoader
from app.ingestion.loaders.common import title_from_filename
from app.ingestion.models import ParsedDocument, ParsingLimits, Segment
from app.utils.errors import ParseError, ResourceLimitError
from app.utils.serialization import to_jsonable


class PDFLoader(BaseLoader):
    """Extract page-aware text and document metadata from PDF files."""

    file_type = "pdf"

    def parse(self, data: bytes, filename: str, limits: ParsingLimits) -> ParsedDocument:
        try:
            import pymupdf
        except ImportError as exc:  # pragma: no cover - dependency is pinned
            raise ParseError("PyMuPDF is not installed; cannot parse PDF documents.") from exc

        try:
            document = pymupdf.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise ParseError(f"Failed to open PDF document: {type(exc).__name__}") from exc

        try:
            if document.needs_pass:
                raise ParseError("Encrypted PDF documents are not supported.")
            page_count = int(document.page_count)
            if page_count == 0:
                raise ParseError("PDF document contains no pages.")
            if page_count > limits.max_pdf_pages:
                raise ResourceLimitError(
                    f"PDF has {page_count} pages, exceeding the configured limit of {limits.max_pdf_pages}."
                )

            raw_metadata: dict[str, Any] = dict(document.metadata or {})
            segments: list[Segment] = []
            empty_pages: list[int] = []
            for page_index in range(page_count):
                page = document.load_page(page_index)
                text = page.get_text("text") or ""
                if text.strip():
                    segments.append(
                        Segment(
                            text=text,
                            page_number=page_index + 1,
                            metadata={"page_number": page_index + 1},
                        )
                    )
                else:
                    empty_pages.append(page_index + 1)
        except (ParseError, ResourceLimitError):
            raise
        except Exception as exc:
            raise ParseError(f"Failed to parse PDF document: {type(exc).__name__}") from exc
        finally:
            document.close()

        if not segments:
            raise ParseError("PDF contains no extractable text (it may be a scanned image).")

        normalized_meta: dict[str, Any] = {}
        for key, value in raw_metadata.items():
            if value is None or value == "":
                continue
            normalized_meta[str(key)] = to_jsonable(value)

        title = str(normalized_meta.get("title") or "").strip() or title_from_filename(filename)
        metadata: dict[str, Any] = {
            **normalized_meta,
            "title": title,
            "page_count": page_count,
            "author": str(normalized_meta.get("author") or ""),
            "subject": str(normalized_meta.get("subject") or ""),
            "keywords": str(normalized_meta.get("keywords") or ""),
            "creator": str(normalized_meta.get("creator") or ""),
            "producer": str(normalized_meta.get("producer") or ""),
            "creation_date": str(
                normalized_meta.get("creationDate") or normalized_meta.get("creation_date") or ""
            ),
            "modification_date": str(
                normalized_meta.get("modDate") or normalized_meta.get("modification_date") or ""
            ),
        }
        if empty_pages:
            metadata["empty_pages"] = empty_pages
            metadata["empty_page_count"] = len(empty_pages)

        content = "\n\n".join(segment.text.strip() for segment in segments)
        return ParsedDocument(
            content=content,
            segments=segments,
            metadata=metadata,
            page_count=page_count,
        )
