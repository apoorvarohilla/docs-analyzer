"""
Orchestrates the full document processing pipeline:
  1. Extract text from the uploaded file.
  2. Send the text to the LLM for structured analysis.
  3. Persist results (or errors) back onto the Document model.

This module is shared by both the synchronous API view path and the
asynchronous Celery task path so behavior is identical either way.
"""
import logging

from documents.services.extractors import extract_text, TextExtractionError
from documents.services.llm_service import analyze_document, LLMServiceError

logger = logging.getLogger("documents")


def process_document(document) -> None:
    """
    Run the full extraction + LLM analysis pipeline for a Document instance,
    mutating and saving its state (extracted_text / llm_* fields / status).

    Any failure is caught, logged, and recorded on the document itself
    (status=FAILED, error_message set) rather than raised, so callers
    (views, celery tasks) can treat this as "fire and check document.status".
    """
    document.mark_processing()
    logger.info("Started processing document id=%s filename=%s", document.id, document.original_filename)

    try:
        extracted_text = extract_text(document.file.path, document.file_type)
    except TextExtractionError as exc:
        logger.error("Text extraction failed for document id=%s: %s", document.id, exc)
        document.mark_failed(f"Text extraction failed: {exc}")
        return
    except Exception as exc:  # noqa: BLE001 - guard against unexpected extractor errors
        logger.exception("Unexpected error extracting text for document id=%s", document.id)
        document.mark_failed(f"Unexpected error during text extraction: {exc}")
        return

    document.extracted_text = extracted_text
    document.save(update_fields=["extracted_text", "updated_at"])

    try:
        llm_result = analyze_document(extracted_text)
    except LLMServiceError as exc:
        logger.error("LLM analysis failed for document id=%s: %s", document.id, exc)
        document.mark_failed(f"LLM analysis failed: {exc}")
        return
    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected error during LLM analysis for document id=%s", document.id)
        document.mark_failed(f"Unexpected error during LLM analysis: {exc}")
        return

    document.mark_completed(llm_result)
    logger.info("Completed processing document id=%s", document.id)
