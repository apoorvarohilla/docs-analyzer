"""
Celery tasks (Bonus: Celery Background Processing).

Enabled/disabled via the USE_CELERY setting. When disabled, documents are
processed synchronously inside the upload request instead (see views.py).
"""
import logging

from celery import shared_task

logger = logging.getLogger("documents")


@shared_task(bind=True, max_retries=2, default_retry_delay=10)
def process_document_task(self, document_id: int):
    """Asynchronously run the extraction + LLM pipeline for a document."""
    from documents.models import Document
    from documents.services.processing import process_document

    try:
        document = Document.objects.get(id=document_id)
    except Document.DoesNotExist:
        logger.error("process_document_task: Document id=%s not found", document_id)
        return

    process_document(document)
    return {"document_id": document.id, "status": document.status}
