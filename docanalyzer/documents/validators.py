"""
Custom validators for uploaded documents.
"""
import os
from django.conf import settings
from django.core.exceptions import ValidationError


def validate_file_extension(value):
    """Ensure the uploaded file has an allowed extension (.pdf, .docx, .txt)."""
    ext = os.path.splitext(value.name)[1].lower()
    if ext not in settings.ALLOWED_UPLOAD_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file type '{ext}'. Allowed types are: "
            f"{', '.join(settings.ALLOWED_UPLOAD_EXTENSIONS)}"
        )


def validate_file_size(value):
    """Ensure the uploaded file does not exceed the configured max size."""
    if value.size > settings.MAX_UPLOAD_SIZE_BYTES:
        raise ValidationError(
            f"File too large ({value.size / (1024 * 1024):.2f} MB). "
            f"Maximum allowed size is {settings.MAX_UPLOAD_SIZE_MB} MB."
        )


def validate_not_empty(value):
    """Ensure the uploaded file is not empty (0 bytes)."""
    if value.size == 0:
        raise ValidationError("Uploaded file is empty.")
