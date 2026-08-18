import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def txt_file():
    content = b"This is a simple test document. It has a few sentences for testing purposes."
    return SimpleUploadedFile("sample.txt", content, content_type="text/plain")


@pytest.fixture
def empty_txt_file():
    return SimpleUploadedFile("empty.txt", b"", content_type="text/plain")


@pytest.fixture
def invalid_file():
    return SimpleUploadedFile("malware.exe", b"binary-content", content_type="application/octet-stream")


@pytest.fixture
def mock_llm_response(mocker):
    """Mock analyze_document so tests don't make real network calls to an LLM."""
    return mocker.patch(
        "documents.services.processing.analyze_document",
        return_value={
            "title": "Test Document",
            "summary": "A short test summary.",
            "keywords": ["test", "document", "sample"],
            "language": "English",
            "word_count": 13,
            "raw_response": {"provider": "mock", "raw_text": "{}"},
        },
    )
