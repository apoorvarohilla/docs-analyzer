"""
Text extraction utilities for PDF, DOCX, and TXT files.

Each extractor takes a file path (or file-like object) and returns the
extracted plain text as a string. All extractors raise `TextExtractionError`
on failure so the caller can handle it uniformly.
"""
import logging

import docx
import PyPDF2

logger = logging.getLogger("documents")


class TextExtractionError(Exception):
    """Raised when text cannot be extracted from a document."""


def extract_pdf_text(file_path: str) -> str:
    """Extract text from a PDF using PyPDF2, falling back to pdfplumber
    for scanned/complex layouts where PyPDF2 returns little or no text."""
    text_chunks = []
    try:
        with open(file_path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            if reader.is_encrypted:
                try:
                    reader.decrypt("")
                except Exception as exc:
                    raise TextExtractionError(f"PDF is encrypted and could not be opened: {exc}")
            for page in reader.pages:
                page_text = page.extract_text() or ""
                text_chunks.append(page_text)
        text = "\n".join(text_chunks).strip()
        if text:
            return text
    except TextExtractionError:
        raise
    except Exception as exc:
        logger.warning("PyPDF2 extraction failed for %s: %s. Falling back to pdfplumber.", file_path, exc)

    # Fallback: pdfplumber handles some layouts PyPDF2 struggles with.
    try:
        import pdfplumber

        with pdfplumber.open(file_path) as pdf:
            text_chunks = [page.extract_text() or "" for page in pdf.pages]
        text = "\n".join(text_chunks).strip()
        return text
    except Exception as exc:
        raise TextExtractionError(f"Failed to extract text from PDF: {exc}")


def extract_docx_text(file_path: str) -> str:
    """Extract text from a DOCX file, including paragraphs and table cells."""
    try:
        document = docx.Document(file_path)
        parts = [p.text for p in document.paragraphs if p.text]

        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text:
                        parts.append(cell.text)

        return "\n".join(parts).strip()
    except Exception as exc:
        raise TextExtractionError(f"Failed to extract text from DOCX: {exc}")


def extract_txt_text(file_path: str) -> str:
    """Extract text from a plain text file, trying common encodings."""
    encodings = ["utf-8", "utf-8-sig", "latin-1"]
    last_error = None
    for encoding in encodings:
        try:
            with open(file_path, "r", encoding=encoding) as f:
                return f.read().strip()
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except Exception as exc:
            raise TextExtractionError(f"Failed to read TXT file: {exc}")
    raise TextExtractionError(f"Could not decode TXT file with any known encoding: {last_error}")


EXTRACTORS = {
    "pdf": extract_pdf_text,
    "docx": extract_docx_text,
    "txt": extract_txt_text,
}


def extract_text(file_path: str, file_type: str) -> str:
    """Dispatch to the correct extractor based on file_type ('pdf'|'docx'|'txt')."""
    extractor = EXTRACTORS.get(file_type)
    if extractor is None:
        raise TextExtractionError(f"Unsupported file type: {file_type}")

    text = extractor(file_path)
    if not text or not text.strip():
        raise TextExtractionError(
            "No text could be extracted from the document (file may be empty, "
            "image-only, or corrupted)."
        )
    return text
