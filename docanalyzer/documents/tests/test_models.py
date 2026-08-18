import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from documents.models import Document

pytestmark = pytest.mark.django_db


def make_document(**kwargs):
    defaults = dict(
        file=SimpleUploadedFile("test.txt", b"hello world", content_type="text/plain"),
        original_filename="test.txt",
        file_type="txt",
        file_size=11,
    )
    defaults.update(kwargs)
    return Document.objects.create(**defaults)


def test_document_created_with_default_pending_status():
    doc = make_document()
    assert doc.status == Document.Status.PENDING
    assert doc.retry_count == 0
    assert doc.extracted_text == ""


def test_document_str_representation():
    doc = make_document()
    assert str(doc.id) in str(doc)
    assert doc.original_filename in str(doc)


def test_mark_processing_sets_status_and_timestamp():
    doc = make_document()
    assert doc.processing_started_at is None
    doc.mark_processing()
    doc.refresh_from_db()
    assert doc.status == Document.Status.PROCESSING
    assert doc.processing_started_at is not None


def test_mark_completed_populates_llm_fields():
    doc = make_document()
    doc.mark_completed(
        {
            "title": "My Title",
            "summary": "My summary.",
            "keywords": ["a", "b"],
            "language": "English",
            "word_count": 2,
            "raw_response": {"provider": "mock"},
        }
    )
    doc.refresh_from_db()
    assert doc.status == Document.Status.COMPLETED
    assert doc.llm_title == "My Title"
    assert doc.llm_summary == "My summary."
    assert doc.llm_keywords == ["a", "b"]
    assert doc.llm_language == "English"
    assert doc.llm_word_count == 2
    assert doc.processed_at is not None
    assert doc.error_message == ""


def test_mark_failed_sets_error_and_status():
    doc = make_document()
    doc.mark_failed("Something went wrong")
    doc.refresh_from_db()
    assert doc.status == Document.Status.FAILED
    assert "Something went wrong" in doc.error_message
    assert doc.processed_at is not None


def test_documents_ordered_by_most_recent_first():
    doc1 = make_document(original_filename="first.txt")
    doc2 = make_document(original_filename="second.txt")
    docs = list(Document.objects.all())
    assert docs[0].id == doc2.id
    assert docs[1].id == doc1.id
