"""Upload validation, file signature detection and preprocessing tests."""

from __future__ import annotations

import pytest

from app.ingestion.models import ParsedDocument, Segment
from app.ingestion.validation.file_validation import (
    FileValidator,
    detect_file_type,
    sanitize_filename,
    validate_upload_metadata,
)
from app.preprocessing.cleaning import clean_text
from app.preprocessing.metadata_extraction import extract_document_metadata, heading_outline
from app.preprocessing.normalization import normalize_document, normalize_text
from app.utils.errors import (
    EmptyFileError,
    FileTooLargeError,
    FileValidationError,
    ParseError,
    UnsupportedFileTypeError,
)
from tests.helpers import make_csv, make_docx, make_markdown, make_pdf, make_text, make_xls, make_xlsx


@pytest.fixture
def validator(settings) -> FileValidator:
    return FileValidator(settings)


def test_sanitize_filename_strips_paths_and_controls() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("C:\\Users\\me\\report.pdf") == "report.pdf"
    assert sanitize_filename("bad\x00name\x1f.txt") == "badname.txt"
    assert sanitize_filename("...") == "upload"
    assert sanitize_filename("") == "upload"
    assert sanitize_filename(None) == "upload"
    long_name = "a" * 300 + ".pdf"
    result = sanitize_filename(long_name)
    assert len(result) <= 200
    assert result.endswith(".pdf")


def test_validator_accepts_all_formats(validator: FileValidator) -> None:
    cases = [
        ("doc.pdf", make_pdf(["Hello world"]), "pdf", ".pdf"),
        ("doc.docx", make_docx(), "docx", ".docx"),
        ("doc.xlsx", make_xlsx(), "xlsx", ".xlsx"),
        ("doc.xls", make_xls(), "xls", ".xls"),
        ("doc.csv", make_csv(), "csv", ".csv"),
        ("doc.md", make_markdown(), "markdown", ".md"),
        ("doc.txt", make_text(), "text", ".txt"),
    ]
    for filename, data, file_type, extension in cases:
        validated = validator.validate(data, filename)
        assert validated.filename == filename
        assert validated.file_type == file_type
        assert validated.extension == extension
        assert validated.size_bytes == len(data)
        assert len(validated.content_hash) == 64


def test_validator_rejects_empty(validator: FileValidator) -> None:
    with pytest.raises(EmptyFileError):
        validator.validate(b"", "empty.txt")


def test_validator_rejects_extension_mismatch(validator: FileValidator) -> None:
    with pytest.raises(FileValidationError, match="does not match"):
        validator.validate(make_text(), "fake.pdf")
    with pytest.raises(FileValidationError, match="does not match"):
        validator.validate(b"not a zip", "fake.docx")
    with pytest.raises(UnsupportedFileTypeError):
        validator.validate(b"hello", "notes.exe")
    with pytest.raises(UnsupportedFileTypeError):
        validator.validate(b"hello", "noextension")


def test_validator_honors_allowed_extensions(case_root) -> None:
    from tests.helpers import make_settings

    settings = make_settings(case_root, allowed_extensions=[".txt"])
    validator = FileValidator(settings)
    assert validator.validate(b"hello", "a.txt").file_type == "text"
    with pytest.raises(UnsupportedFileTypeError, match="disabled by configuration"):
        validator.validate(make_markdown(), "a.md")


def test_validator_rejects_oversized_file(case_root) -> None:
    from tests.helpers import make_settings

    settings = make_settings(case_root, max_upload_size_mb=1)
    validator = FileValidator(settings)
    with pytest.raises(FileTooLargeError):
        validator.validate(b"a" * (1024 * 1024 + 1), "big.txt")


def test_detect_file_type_for_binary_and_text() -> None:
    assert detect_file_type(make_pdf(["x"])) == "pdf"
    assert detect_file_type(make_docx()) == "docx"
    assert detect_file_type(make_xlsx()) == "xlsx"
    assert detect_file_type(make_xls()) == "xls"
    assert detect_file_type(b"plain text") == "text"
    assert detect_file_type(b"\x00\x01\x02\x03") is None


def test_validate_upload_metadata_normalizes() -> None:
    assert validate_upload_metadata(None) == {}
    assert validate_upload_metadata({"tag": ["a", "b"]}) == {"tag": ["a", "b"]}


def test_clean_and_normalize_text() -> None:
    dirty = "  Hello\u00a0\u200bworld\t\tagain\r\n\r\n\r\n\r\nSecond\u0000line  "
    cleaned = clean_text(dirty)
    assert "\u200b" not in cleaned
    assert "\u00a0" not in cleaned
    assert "\x00" not in cleaned
    assert "\n\n\n" not in cleaned
    assert normalize_text("ﬁle  NAME") == "file NAME"
    assert normalize_text("") == ""


def test_normalize_document_drops_empty_segments() -> None:
    document = ParsedDocument(
        content="a",
        segments=[Segment(text="  \u200b\x00  "), Segment(text="Hello   world")],
        metadata={"title": "T"},
    )
    normalized = normalize_document(document)
    assert len(normalized.segments) == 1
    assert normalized.content == "Hello world"
    assert normalized.metadata["empty_segment_count"] == 1

    with pytest.raises(ParseError):
        normalize_document(ParsedDocument(content="", segments=[Segment(text="   ")]))


def test_extract_document_metadata_enriches_fields() -> None:
    document = ParsedDocument(
        content="# Intro\n\nSome words here.\n\n## Details\n\nMore words.",
        segments=[Segment(text="content")],
        metadata={"author": "Ada"},
    )
    enriched = extract_document_metadata(document, "guide.md", "markdown")
    assert enriched.metadata["title"] == "Intro"
    assert enriched.metadata["filename"] == "guide.md"
    assert enriched.metadata["file_type"] == "markdown"
    assert enriched.metadata["headings"] == ["Intro", "Details"]
    assert enriched.metadata["heading_count"] == 2
    assert enriched.metadata["word_count"] == len(document.content.split())
    assert enriched.metadata["char_count"] == len(document.content)
    assert enriched.metadata["author"] == "Ada"
    outline = heading_outline(enriched)
    assert outline == [
        {"level": 1, "title": "Intro"},
        {"level": 2, "title": "Details"},
    ]
