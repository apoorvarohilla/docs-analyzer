import os
import uuid

from django.db import models
from django.utils import timezone

from documents.validators import validate_file_extension, validate_file_size, validate_not_empty


def document_upload_path(instance, filename):
    """
    Store uploaded documents under media/documents/<year>/<month>/<day>/<uuid>_<filename>
    to avoid name collisions while keeping the original name discoverable.
    """
    today = timezone.now()
    unique_prefix = uuid.uuid4().hex[:8]
    safe_filename = os.path.basename(filename)
    return f"documents/{today:%Y/%m/%d}/{unique_prefix}_{safe_filename}"


class Document(models.Model):
    """
    Represents an uploaded document, its extracted text, processing status,
    and the structured summary returned by the LLM.
    """

    class FileType(models.TextChoices):
        PDF = "pdf", "PDF"
        DOCX = "docx", "DOCX"
        TXT = "txt", "TXT"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    # --- File metadata -------------------------------------------------
    file = models.FileField(
        upload_to=document_upload_path,
        validators=[validate_file_extension, validate_file_size, validate_not_empty],
    )
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10, choices=FileType.choices)
    file_size = models.PositiveIntegerField(help_text="File size in bytes")

    # --- Processing state ------------------------------------------------
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    error_message = models.TextField(blank=True, default="")
    retry_count = models.PositiveIntegerField(default=0)

    # --- Extracted content ------------------------------------------------
    extracted_text = models.TextField(blank=True, default="")

    # --- LLM structured response --------------------------------------
    llm_title = models.CharField(max_length=500, blank=True, default="")
    llm_summary = models.TextField(blank=True, default="")
    llm_keywords = models.JSONField(blank=True, null=True, default=list)
    llm_language = models.CharField(max_length=50, blank=True, default="")
    llm_word_count = models.PositiveIntegerField(null=True, blank=True)
    llm_raw_response = models.JSONField(blank=True, null=True, default=dict)

    # --- Timestamps ------------------------------------------------------
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    processing_started_at = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-uploaded_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["-uploaded_at"]),
        ]

    def __str__(self):
        return f"Document({self.id}, {self.original_filename}, {self.status})"

    def mark_processing(self):
        self.status = self.Status.PROCESSING
        self.processing_started_at = timezone.now()
        self.save(update_fields=["status", "processing_started_at", "updated_at"])

    def mark_completed(self, llm_data: dict):
        self.status = self.Status.COMPLETED
        self.llm_title = llm_data.get("title", "") or ""
        self.llm_summary = llm_data.get("summary", "") or ""
        self.llm_keywords = llm_data.get("keywords", []) or []
        self.llm_language = llm_data.get("language", "") or ""
        self.llm_word_count = llm_data.get("word_count")
        self.llm_raw_response = llm_data.get("raw_response", {})
        self.error_message = ""
        self.processed_at = timezone.now()
        self.save()

    def mark_failed(self, error_message: str):
        self.status = self.Status.FAILED
        self.error_message = str(error_message)[:5000]
        self.processed_at = timezone.now()
        self.save(update_fields=["status", "error_message", "processed_at", "updated_at"])
