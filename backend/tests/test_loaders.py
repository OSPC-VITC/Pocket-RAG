"""Document loader tests for every supported format."""

from __future__ import annotations

import pytest

from app.ingestion.loaders import get_loader, loaders, parse_document
from app.ingestion.models import ParsingLimits
from app.utils.errors import ParseError, ResourceLimitError, UnsupportedFileTypeError
from tests.helpers import make_csv, make_docx, make_markdown, make_pdf, make_text, make_xls, make_xlsx


@pytest.fixture
def limits() -> ParsingLimits:
    return ParsingLimits(max_pdf_pages=50, max_table_rows=1000, max_sheets=10, max_docx_blocks=1000)


def test_registry_has_all_formats() -> None:
    assert set(loaders()) == {"pdf", "docx", "xlsx", "xls", "csv", "markdown", "text"}
    with pytest.raises(UnsupportedFileTypeError):
        get_loader("rtf")


def test_pdf_loader_pages_and_metadata(limits: ParsingLimits) -> None:
    data = make_pdf(["First page about pandas", "Second page about penguins"])
    document = parse_document(data, "animals.pdf", "pdf", limits)
    assert document.page_count == 2
    assert len(document.segments) == 2
    assert [segment.page_number for segment in document.segments] == [1, 2]
    assert "pandas" in document.content
    assert "penguins" in document.content
    assert document.metadata["page_count"] == 2
    assert document.metadata["title"] == "animals"


def test_pdf_loader_handles_blank_pages(limits: ParsingLimits) -> None:
    import pymupdf

    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Only text")
    pdf.new_page()
    data = pdf.tobytes()
    pdf.close()
    document = parse_document(bytes(data), "mixed.pdf", "pdf", limits)
    assert document.metadata["empty_pages"] == [2]
    assert document.metadata["empty_page_count"] == 1


def test_pdf_loader_rejects_bad_data_and_limits(limits: ParsingLimits) -> None:
    with pytest.raises(ParseError):
        parse_document(b"%PDF-1.7 broken", "broken.pdf", "pdf", limits)
    with pytest.raises(ParseError, match="no extractable text"):
        parse_document(make_pdf([""]), "blank.pdf", "pdf", limits)
    small_limits = limits.model_copy(update={"max_pdf_pages": 1})
    with pytest.raises(ResourceLimitError):
        parse_document(make_pdf(["one", "two"]), "two.pdf", "pdf", small_limits)


def test_docx_loader_headings_and_tables(limits: ParsingLimits) -> None:
    document = parse_document(make_docx(), "handbook.docx", "docx", limits)
    assert document.metadata["title"] == "Employee Handbook"
    assert document.metadata["author"] == "People Team"
    assert document.metadata["headings"] == ["Leave Policy"]
    assert document.metadata["table_count"] == 1
    assert "# Leave Policy" in document.content
    assert "twenty days" in document.content
    assert "| Annual | 20 |" in document.content
    assert document.headings == ["Leave Policy"]


def test_docx_loader_rejects_corrupt_data(limits: ParsingLimits) -> None:
    with pytest.raises(ParseError):
        parse_document(b"PK\x03\x04 broken", "bad.docx", "docx", limits)


def test_xlsx_loader_reads_all_sheets(limits: ParsingLimits) -> None:
    document = parse_document(make_xlsx(), "sales.xlsx", "xlsx", limits)
    assert document.sheet_names == ["Sales", "Targets"]
    assert document.metadata["sheet_names"] == ["Sales", "Targets"]
    assert len(document.segments) == 2
    assert [segment.sheet_name for segment in document.segments] == ["Sales", "Targets"]
    assert "| North | 100 |" in document.content
    assert "## Sheet: Targets" in document.content
    assert document.columns == ["region", "revenue"]


def test_xls_loader_reads_legacy_workbook(limits: ParsingLimits) -> None:
    document = parse_document(make_xls(), "inventory.xls", "xls", limits)
    assert document.sheet_names == ["Inventory"]
    assert "| bolts | 12 |" in document.content
    assert document.metadata["row_count"] == 2


def test_excel_loader_enforces_limits(limits: ParsingLimits) -> None:
    small = limits.model_copy(update={"max_sheets": 1})
    with pytest.raises(ResourceLimitError):
        parse_document(make_xlsx(), "sales.xlsx", "xlsx", small)
    tight_rows = limits.model_copy(update={"max_table_rows": 1})
    with pytest.raises(ResourceLimitError):
        parse_document(make_xlsx(), "sales.xlsx", "xlsx", tight_rows)


def test_csv_loader(limits: ParsingLimits) -> None:
    document = parse_document(make_csv(), "cities.csv", "csv", limits)
    assert document.columns == ["city", "population"]
    assert document.metadata["row_count"] == 2
    assert "| Paris | 2100000 |" in document.content
    assert document.metadata["title"] == "cities"


def test_csv_loader_rejects_empty(limits: ParsingLimits) -> None:
    with pytest.raises(ParseError):
        parse_document(b"\n", "empty.csv", "csv", limits)


def test_markdown_loader(limits: ParsingLimits) -> None:
    document = parse_document(make_markdown(), "deploy-guide.md", "markdown", limits)
    assert document.headings == ["Deployment Guide", "Rollback"]
    assert document.metadata["title"] == "Deployment Guide"
    assert document.metadata["heading_count"] == 2
    assert "rollback script" in document.content


def test_text_loader_and_encoding(limits: ParsingLimits) -> None:
    document = parse_document(make_text(), "notes.txt", "text", limits)
    assert document.metadata["title"] == "notes"
    assert "quarterly planning" in document.content
    utf16 = "Hello UTF16".encode("utf-16")
    decoded = parse_document(utf16, "utf16.txt", "text", limits)
    assert decoded.content == "Hello UTF16"
    with pytest.raises(ParseError):
        parse_document(b"   \n\t", "blank.txt", "text", limits)
