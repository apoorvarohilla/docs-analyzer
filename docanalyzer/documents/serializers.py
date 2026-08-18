import os

from django.conf import settings
from rest_framework import serializers

from documents.models import Document


class DocumentUploadSerializer(serializers.ModelSerializer):
    """Used for validating & creating a Document from an uploaded file."""

    class Meta:
        model = Document
        fields = ["id", "file"]
        read_only_fields = ["id"]

    def validate_file(self, value):
        ext = os.path.splitext(value.name)[1].lower().lstrip(".")
        if ext not in [t.value for t in Document.FileType]:
            raise serializers.ValidationError(
                f"Unsupported file extension '.{ext}'. Allowed: pdf, docx, txt."
            )
        if value.size == 0:
            raise serializers.ValidationError("Uploaded file is empty.")
        if value.size > settings.MAX_UPLOAD_SIZE_BYTES:
            raise serializers.ValidationError(
                f"File too large ({value.size / (1024 * 1024):.2f} MB). "
                f"Maximum allowed size is {settings.MAX_UPLOAD_SIZE_MB} MB."
            )
        return value

    def create(self, validated_data):
        uploaded_file = validated_data["file"]
        ext = os.path.splitext(uploaded_file.name)[1].lower().lstrip(".")
        return Document.objects.create(
            file=uploaded_file,
            original_filename=uploaded_file.name,
            file_type=ext,
            file_size=uploaded_file.size,
        )


class DocumentListSerializer(serializers.ModelSerializer):
    """Lightweight representation for the list endpoint."""

    file_url = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "original_filename",
            "file_type",
            "file_size",
            "status",
            "llm_title",
            "uploaded_at",
            "processed_at",
            "file_url",
        ]

    def get_file_url(self, obj):
        request = self.context.get("request")
        if not obj.file:
            return None
        url = obj.file.url
        return request.build_absolute_uri(url) if request else url


class DocumentDetailSerializer(serializers.ModelSerializer):
    """Full representation including extracted text and LLM analysis."""

    file_url = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "original_filename",
            "file_type",
            "file_size",
            "status",
            "error_message",
            "retry_count",
            "extracted_text",
            "llm_title",
            "llm_summary",
            "llm_keywords",
            "llm_language",
            "llm_word_count",
            "llm_raw_response",
            "uploaded_at",
            "updated_at",
            "processing_started_at",
            "processed_at",
            "file_url",
        ]

    def get_file_url(self, obj):
        request = self.context.get("request")
        if not obj.file:
            return None
        url = obj.file.url
        return request.build_absolute_uri(url) if request else url
