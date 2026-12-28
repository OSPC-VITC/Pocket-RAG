"""Safe local file storage for uploaded documents."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from app.utils.errors import FileValidationError

_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_EXT_PATTERN = re.compile(r"^\.[a-z0-9]{1,12}$")


class FileStorage:
    """Store raw uploaded files outside the web root using generated names."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, document_id: str, extension: str) -> Path:
        if not _ID_PATTERN.match(document_id):
            raise FileValidationError("Invalid document identifier for storage path.")
        ext = extension.lower()
        if not _EXT_PATTERN.match(ext):
            raise FileValidationError("Invalid file extension for storage path.")
        candidate = (self.root / f"{document_id}{ext}").resolve()
        if not candidate.is_relative_to(self.root):
            raise FileValidationError("Resolved storage path escapes the storage root.")
        return candidate

    def save(self, document_id: str, extension: str, data: bytes) -> Path:
        """Atomically persist raw document bytes and return the stored path."""
        target = self._resolve(document_id, extension)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix="upload-", suffix=".tmp", dir=str(self.root))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, target)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return target

    def read(self, document_id: str, extension: str) -> bytes:
        """Read stored bytes for a document."""
        return self._resolve(document_id, extension).read_bytes()

    def delete(self, document_id: str, extension: str) -> bool:
        """Delete a stored file, returning True when a file was removed."""
        path = self._resolve(document_id, extension)
        try:
            path.unlink()
            return True
        except FileNotFoundError:
            return False

    def exists(self, document_id: str, extension: str) -> bool:
        """Check whether a stored file exists."""
        return self._resolve(document_id, extension).exists()
