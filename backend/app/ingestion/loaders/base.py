"""Base class for document loaders."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.ingestion.models import ParsedDocument, ParsingLimits


class BaseLoader(ABC):
    """Parse raw document bytes into a structured :class:`ParsedDocument`."""

    file_type: str = ""

    @abstractmethod
    def parse(self, data: bytes, filename: str, limits: ParsingLimits) -> ParsedDocument:
        """Parse document bytes or raise an :class:`AppError`."""
