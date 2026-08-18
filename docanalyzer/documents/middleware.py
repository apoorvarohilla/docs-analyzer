"""
Bonus: Logging Middleware.

Captures structured logs for every API request: method, path, status code,
duration in ms, and (on error) the exception. Logs go to both console and
logs/requests.log (see LOGGING config in settings.py).
"""
import logging
import time

logger = logging.getLogger("documents.request")


class RequestLoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start_time = time.monotonic()
        response = self.get_response(request)
        duration_ms = (time.monotonic() - start_time) * 1000

        logger.info(
            "%s %s -> %s (%.2fms)",
            request.method,
            request.get_full_path(),
            response.status_code,
            duration_ms,
        )
        return response

    def process_exception(self, request, exception):
        logger.error(
            "Unhandled exception on %s %s: %s",
            request.method,
            request.get_full_path(),
            exception,
            exc_info=True,
        )
        return None
