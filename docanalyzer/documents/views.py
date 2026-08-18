import logging

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response
from rest_framework.views import APIView

from documents.models import Document
from documents.serializers import (
    DocumentUploadSerializer,
    DocumentListSerializer,
    DocumentDetailSerializer,
)

logger = logging.getLogger("documents")


class DocumentUploadView(APIView):
    """
    POST /api/documents/upload/

    Accepts a multipart/form-data upload with a single field `file`
    (.pdf, .docx, or .txt). Validates, extracts text, sends it to the LLM,
    and returns the fully processed document.

    If USE_CELERY=True, processing is dispatched to a background worker
    and the endpoint returns immediately with status="pending"; poll
    GET /api/documents/<id>/ for the result.
    """

    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, *args, **kwargs):
        if "file" not in request.FILES:
            return Response(
                {"error": {"status_code": 400, "detail": "No file provided. Include a 'file' field."}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = DocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            document = serializer.save()
        except DjangoValidationError as exc:
            return Response(
                {"error": {"status_code": 400, "detail": exc.messages}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        logger.info("Document uploaded: id=%s filename=%s", document.id, document.original_filename)

        if settings.USE_CELERY:
            from documents.tasks import process_document_task

            process_document_task.delay(document.id)
        else:
            from documents.services.processing import process_document

            process_document(document)

        document.refresh_from_db()
        response_serializer = DocumentDetailSerializer(document, context={"request": request})

        response_status = (
            status.HTTP_202_ACCEPTED if settings.USE_CELERY else status.HTTP_201_CREATED
        )
        return Response(response_serializer.data, status=response_status)


class DocumentListView(ListAPIView):
    """
    GET /api/documents/

    Returns a paginated list of processed documents. Supports optional
    filtering via `?status=completed|pending|processing|failed`.
    """

    serializer_class = DocumentListSerializer

    def get_queryset(self):
        queryset = Document.objects.all()
        status_filter = self.request.query_params.get("status")
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        return queryset


class DocumentDetailView(RetrieveAPIView):
    """
    GET /api/documents/<id>/

    Returns full details for a specific document, including extracted text
    and the structured LLM analysis.
    """

    queryset = Document.objects.all()
    serializer_class = DocumentDetailSerializer
    lookup_field = "id"


class DocumentRetryView(APIView):
    """
    POST /api/documents/<id>/retry/

    Re-runs the extraction + LLM pipeline for a document that previously
    failed (or for any document, to regenerate its analysis).
    """

    def post(self, request, id, *args, **kwargs):
        document = get_object_or_404(Document, id=id)
        document.retry_count += 1
        document.save(update_fields=["retry_count"])

        if settings.USE_CELERY:
            from documents.tasks import process_document_task

            process_document_task.delay(document.id)
            document.refresh_from_db()
            serializer = DocumentDetailSerializer(document, context={"request": request})
            return Response(serializer.data, status=status.HTTP_202_ACCEPTED)

        from documents.services.processing import process_document

        process_document(document)
        document.refresh_from_db()
        serializer = DocumentDetailSerializer(document, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class DocumentDeleteView(APIView):
    """
    DELETE /api/documents/<id>/

    Deletes a document record and its underlying file.
    """

    def delete(self, request, id, *args, **kwargs):
        document = get_object_or_404(Document, id=id)
        if document.file:
            document.file.delete(save=False)
        document.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
