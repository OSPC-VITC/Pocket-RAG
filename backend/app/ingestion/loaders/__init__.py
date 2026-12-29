"""Loader registry mapping detected file types to loader instances."""

from __future__ import annotations

from app.ingestion.loaders.base import BaseLoader
from app.ingestion.loaders.csv_loader import CSVLoader
from app.ingestion.loaders.docx_loader import DOCXLoader
from app.ingestion.loaders.excel_loader import ExcelLoader
from app.ingestion.loaders.markdown_loader import MarkdownLoader
from app.ingestion.loaders.pdf_loader import PDFLoader
from app.ingestion.loaders.text_loader import TextLoader
from app.ingestion.models import ParsedDocument, ParsingLimits
from app.utils.errors import UnsupportedFileTypeError

_LOADERS: dict[str, BaseLoader] = {
    "pdf": PDFLoader(),
    "docx": DOCXLoader(),
    "xlsx": ExcelLoader("xlsx"),
    "xls": ExcelLoader("xls"),
    "csv": CSVLoader(),
    "markdown": MarkdownLoader(),
    "text": TextLoader(),
}


def get_loader(file_type: str) -> BaseLoader:
    """Return the loader registered for a detected file type."""
    loader = _LOADERS.get(file_type.lower())
    if loader is None:
        raise UnsupportedFileTypeError(f"No loader is registered for file type: {file_type}")
    return loader


def loaders() -> dict[str, BaseLoader]:
    """Return a copy of the loader registry."""
    return dict(_LOADERS)


def parse_document(data: bytes, filename: str, file_type: str, limits: ParsingLimits) -> ParsedDocument:
    """Parse raw document bytes using the loader for ``file_type``."""
    return get_loader(file_type).parse(data, filename, limits)
