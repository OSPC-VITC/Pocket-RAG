"""File validation using magic signatures plus validated extensions."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import PurePosixPath

from app.config import Settings
from app.ingestion.models import ValidatedFile
from app.utils.errors import (
    EmptyFileError,
    FileTooLargeError,
    FileValidationError,
    UnsupportedFileTypeError,
)
from app.utils.identifiers import sha256_hex
from app.utils.serialization import to_jsonable

EXTENSION_TYPES: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".xlsx": "xlsx",
    ".xls": "xls",
    ".csv": "csv",
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "text",
}

BINARY_TYPES = {"pdf", "docx", "xlsx", "xls"}
TEXT_TYPES = {"csv", "markdown", "text"}
PDF_MAGIC = b"%PDF-"
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_MAGICS = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_filename(filename: str | None) -> str:
    """Reduce a client-supplied filename to a safe display name."""
    if not filename or not isinstance(filename, str):
        return "upload"
    cleaned = filename.replace("\\", "/")
    cleaned = PurePosixPath(cleaned).name
    cleaned = _CONTROL_CHARS.sub("", cleaned).strip().strip(".")
    cleaned = cleaned.replace("\x00", "")
    if not cleaned:
        return "upload"
    if len(cleaned) > 200:
        stem, dot, ext = cleaned.rpartition(".")
        if dot and len(ext) <= 12:
            cleaned = stem[: 200 - len(ext) - 1] + "." + ext
        else:
            cleaned = cleaned[:200]
    return cleaned


def _decode_candidate(data: bytes) -> str | None:
    if data.startswith(b"\xef\xbb\xbf"):
        try:
            return data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return None
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    for encoding in ("utf-8", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def _looks_like_text(data: bytes) -> bool:
    if b"\x00" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return False
    decoded = _decode_candidate(data)
    if decoded is None:
        return False
    if not decoded:
        return False
    sample = decoded[:8192]
    control = sum(1 for ch in sample if ord(ch) < 32 and ch not in "\n\r\t\f")
    return (control / max(1, len(sample))) < 0.02


def _zip_document_type(data: bytes) -> str | None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        return None
    if "word/document.xml" in names:
        return "docx"
    if "xl/workbook.xml" in names:
        return "xlsx"
    return None


def detect_file_type(data: bytes) -> str | None:
    """Identify a file from its content signature.

    Returns one of the binary type names, ``"text"`` for decodable textual
    content, or ``None`` when the bytes match no supported signature.
    """
    if data.startswith(PDF_MAGIC) or PDF_MAGIC in data[:1024]:
        return "pdf"
    if data.startswith(OLE_MAGIC):
        return "xls"
    if any(data.startswith(magic) for magic in ZIP_MAGICS):
        return _zip_document_type(data)
    if _looks_like_text(data):
        return "text"
    return None


class FileValidator:
    """Validate upload size, extension, filename and content signature."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def validate(self, data: bytes, filename: str | None) -> ValidatedFile:
        """Validate raw upload bytes against configured rules and signatures."""
        safe_name = sanitize_filename(filename)
        size = len(data)
        if size == 0:
            raise EmptyFileError("Uploaded file is empty.")
        if size > self.settings.upload_size_bytes:
            limit_mb = self.settings.max_upload_size_mb
            raise FileTooLargeError(f"File exceeds the maximum allowed size of {limit_mb} MB.")

        suffix = PurePosixPath(safe_name).suffix.lower()
        if not suffix:
            raise UnsupportedFileTypeError("Uploaded file has no extension.")
        if suffix not in EXTENSION_TYPES:
            raise UnsupportedFileTypeError(f"Unsupported file extension: {suffix}")
        if suffix not in self.settings.allowed_extensions:
            raise UnsupportedFileTypeError(f"File extension {suffix} is disabled by configuration.")

        expected_type = EXTENSION_TYPES[suffix]
        detected = detect_file_type(data)
        if detected is None:
            raise FileValidationError("File content does not match any supported format or is malformed.")
        if expected_type in BINARY_TYPES:
            if detected != expected_type:
                raise FileValidationError(
                    f"File content signature ({detected}) does not match the {suffix} extension."
                )
        else:
            if detected != "text":
                raise FileValidationError(
                    f"File content signature ({detected}) does not match the {suffix} extension."
                )

        return ValidatedFile(
            filename=safe_name,
            extension=suffix,
            file_type=expected_type,
            content_hash=sha256_hex(data),
            size_bytes=size,
        )


def validate_upload_metadata(metadata: dict[str, object] | None) -> dict[str, object]:
    """Ensure optional user metadata is JSON-serializable."""
    return to_jsonable(metadata or {})
