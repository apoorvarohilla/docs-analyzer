from django.contrib import admin

from documents.models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "original_filename",
        "file_type",
        "status",
        "file_size",
        "uploaded_at",
        "processed_at",
    )
    list_filter = ("status", "file_type")
    search_fields = ("original_filename", "llm_title", "extracted_text")
    readonly_fields = (
        "uploaded_at",
        "updated_at",
        "processing_started_at",
        "processed_at",
        "extracted_text",
        "llm_raw_response",
    )
