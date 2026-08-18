import docx
import pytest

from documents.services.extractors import (
    extract_docx_text,
    extract_txt_text,
    extract_text,
    TextExtractionError,
)


def test_extract_txt_text_reads_plain_content(tmp_path):
    file_path = tmp_path / "sample.txt"
    file_path.write_text("Hello, this is a test file.", encoding="utf-8")

    result = extract_txt_text(str(file_path))

    assert result == "Hello, this is a test file."


def test_extract_txt_text_handles_latin1_encoding(tmp_path):
    file_path = tmp_path / "latin1.txt"
    file_path.write_bytes("café résumé".encode("latin-1"))

    result = extract_txt_text(str(file_path))

    assert "caf" in result


def test_extract_docx_text_reads_paragraphs(tmp_path):
    file_path = tmp_path / "sample.docx"
    document = docx.Document()
    document.add_paragraph("First paragraph.")
    document.add_paragraph("Second paragraph.")
    document.save(str(file_path))

    result = extract_docx_text(str(file_path))

    assert "First paragraph." in result
    assert "Second paragraph." in result


def test_extract_docx_text_reads_table_cells(tmp_path):
    file_path = tmp_path / "table.docx"
    document = docx.Document()
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Cell A"
    table.rows[0].cells[1].text = "Cell B"
    document.save(str(file_path))

    result = extract_docx_text(str(file_path))

    assert "Cell A" in result
    assert "Cell B" in result


def test_extract_text_dispatches_by_file_type(tmp_path):
    file_path = tmp_path / "sample.txt"
    file_path.write_text("dispatch test content", encoding="utf-8")

    result = extract_text(str(file_path), "txt")

    assert result == "dispatch test content"


def test_extract_text_raises_for_unsupported_type(tmp_path):
    file_path = tmp_path / "sample.txt"
    file_path.write_text("content", encoding="utf-8")

    with pytest.raises(TextExtractionError):
        extract_text(str(file_path), "xyz")


def test_extract_text_raises_for_empty_document(tmp_path):
    file_path = tmp_path / "empty.txt"
    file_path.write_text("", encoding="utf-8")

    with pytest.raises(TextExtractionError):
        extract_text(str(file_path), "txt")


def test_extract_txt_text_raises_for_missing_file():
    with pytest.raises(TextExtractionError):
        extract_txt_text("/nonexistent/path/file.txt")
