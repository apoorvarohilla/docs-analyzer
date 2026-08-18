from django.urls import path

from documents.views import (
    DocumentUploadView,
    DocumentListView,
    DocumentDetailView,
    DocumentRetryView,
    DocumentDeleteView,
)

urlpatterns = [
    path("documents/upload/", DocumentUploadView.as_view(), name="document-upload"),
    path("documents/", DocumentListView.as_view(), name="document-list"),
    path("documents/<int:id>/", DocumentDetailView.as_view(), name="document-detail"),
    path("documents/<int:id>/retry/", DocumentRetryView.as_view(), name="document-retry"),
    path("documents/<int:id>/delete/", DocumentDeleteView.as_view(), name="document-delete"),
]
