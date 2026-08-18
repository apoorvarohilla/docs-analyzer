import pytest
from django.urls import reverse

from documents.models import Document

pytestmark = pytest.mark.django_db


class TestDocumentUploadView:
    def test_upload_txt_file_success(self, api_client, txt_file, mock_llm_response):
        url = reverse("document-upload")
        response = api_client.post(url, {"file": txt_file}, format="multipart")

        assert response.status_code == 201
        assert response.data["status"] == "completed"
        assert response.data["llm_title"] == "Test Document"
        assert Document.objects.count() == 1

    def test_upload_without_file_returns_400(self, api_client):
        url = reverse("document-upload")
        response = api_client.post(url, {}, format="multipart")

        assert response.status_code == 400
        assert "error" in response.data

    def test_upload_invalid_extension_returns_400(self, api_client, invalid_file):
        url = reverse("document-upload")
        response = api_client.post(url, {"file": invalid_file}, format="multipart")

        assert response.status_code == 400

    def test_upload_empty_file_returns_400(self, api_client, empty_txt_file):
        url = reverse("document-upload")
        response = api_client.post(url, {"file": empty_txt_file}, format="multipart")

        assert response.status_code == 400
        assert Document.objects.count() == 0

    def test_upload_llm_failure_marks_document_failed(self, api_client, txt_file, mocker):
        mocker.patch(
            "documents.services.processing.analyze_document",
            side_effect=Exception("LLM is down"),
        )
        url = reverse("document-upload")
        response = api_client.post(url, {"file": txt_file}, format="multipart")

        assert response.status_code == 201
        assert response.data["status"] == "failed"
        assert "error_message" in response.data


class TestDocumentListView:
    def test_list_returns_uploaded_documents(self, api_client, txt_file, mock_llm_response):
        upload_url = reverse("document-upload")
        api_client.post(upload_url, {"file": txt_file}, format="multipart")

        list_url = reverse("document-list")
        response = api_client.get(list_url)

        assert response.status_code == 200
        assert response.data["count"] == 1

    def test_list_filters_by_status(self, api_client, txt_file, mock_llm_response):
        upload_url = reverse("document-upload")
        api_client.post(upload_url, {"file": txt_file}, format="multipart")

        list_url = reverse("document-list")
        response = api_client.get(list_url, {"status": "failed"})

        assert response.status_code == 200
        assert response.data["count"] == 0


class TestDocumentDetailView:
    def test_detail_returns_full_document(self, api_client, txt_file, mock_llm_response):
        upload_url = reverse("document-upload")
        upload_response = api_client.post(upload_url, {"file": txt_file}, format="multipart")
        doc_id = upload_response.data["id"]

        detail_url = reverse("document-detail", kwargs={"id": doc_id})
        response = api_client.get(detail_url)

        assert response.status_code == 200
        assert response.data["extracted_text"]
        assert response.data["llm_summary"] == "A short test summary."

    def test_detail_404_for_nonexistent_document(self, api_client):
        detail_url = reverse("document-detail", kwargs={"id": 99999})
        response = api_client.get(detail_url)

        assert response.status_code == 404
        assert "error" in response.data


class TestDocumentRetryView:
    def test_retry_reprocesses_document(self, api_client, txt_file, mock_llm_response):
        upload_url = reverse("document-upload")
        upload_response = api_client.post(upload_url, {"file": txt_file}, format="multipart")
        doc_id = upload_response.data["id"]

        retry_url = reverse("document-retry", kwargs={"id": doc_id})
        response = api_client.post(retry_url)

        assert response.status_code == 200
        assert response.data["retry_count"] == 1

    def test_retry_404_for_nonexistent_document(self, api_client):
        retry_url = reverse("document-retry", kwargs={"id": 99999})
        response = api_client.post(retry_url)

        assert response.status_code == 404


class TestDocumentDeleteView:
    def test_delete_removes_document(self, api_client, txt_file, mock_llm_response):
        upload_url = reverse("document-upload")
        upload_response = api_client.post(upload_url, {"file": txt_file}, format="multipart")
        doc_id = upload_response.data["id"]

        delete_url = reverse("document-delete", kwargs={"id": doc_id})
        response = api_client.delete(delete_url)

        assert response.status_code == 204
        assert not Document.objects.filter(id=doc_id).exists()


class TestHealthCheck:
    def test_health_check_returns_ok(self, api_client):
        response = api_client.get("/api/health/")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
