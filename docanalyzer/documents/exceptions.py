"""
Custom DRF exception handler so every error response — validation errors,
404s, unhandled server errors, etc. — comes back in a single consistent
JSON envelope instead of DRF's mixed default formats.
"""
import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_default_exception_handler

logger = logging.getLogger("documents")


def custom_exception_handler(exc, context):
    """
    Wraps DRF's default exception handler to:
      - Normalize the error response shape to {"error": {...}}.
      - Handle Django's ValidationError / Http404 (not natively handled by DRF).
      - Log unexpected (500-level) errors with full context.
    """
    if isinstance(exc, DjangoValidationError):
        exc = drf_exceptions.ValidationError(detail=exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
    if isinstance(exc, Http404):
        exc = drf_exceptions.NotFound()

    response = drf_default_exception_handler(exc, context)

    if response is not None:
        response.data = {
            "error": {
                "status_code": response.status_code,
                "detail": response.data,
            }
        }
        return response

    # Anything falling through here is an unhandled exception (500).
    view = context.get("view")
    logger.exception(
        "Unhandled exception in view %s: %s",
        getattr(view, "__class__", type(view)).__name__ if view else "unknown",
        exc,
    )
    return Response(
        {
            "error": {
                "status_code": 500,
                "detail": "An unexpected server error occurred. Please try again later.",
            }
        },
        status=500,
    )
