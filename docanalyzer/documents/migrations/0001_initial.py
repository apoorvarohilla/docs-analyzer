import documents.models
import documents.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Document",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "file",
                    models.FileField(
                        upload_to=documents.models.document_upload_path,
                        validators=[
                            documents.validators.validate_file_extension,
                            documents.validators.validate_file_size,
                            documents.validators.validate_not_empty,
                        ],
                    ),
                ),
                ("original_filename", models.CharField(max_length=255)),
                (
                    "file_type",
                    models.CharField(
                        choices=[
                            ("pdf", "PDF"),
                            ("docx", "DOCX"),
                            ("txt", "TXT"),
                        ],
                        max_length=10,
                    ),
                ),
                (
                    "file_size",
                    models.PositiveIntegerField(help_text="File size in bytes"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending"),
                            ("processing", "Processing"),
                            ("completed", "Completed"),
                            ("failed", "Failed"),
                        ],
                        db_index=True,
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("error_message", models.TextField(blank=True, default="")),
                ("retry_count", models.PositiveIntegerField(default=0)),
                ("extracted_text", models.TextField(blank=True, default="")),
                ("llm_title", models.CharField(blank=True, default="", max_length=500)),
                ("llm_summary", models.TextField(blank=True, default="")),
                (
                    "llm_keywords",
                    models.JSONField(blank=True, default=list, null=True),
                ),
                ("llm_language", models.CharField(blank=True, default="", max_length=50)),
                (
                    "llm_word_count",
                    models.PositiveIntegerField(blank=True, null=True),
                ),
                (
                    "llm_raw_response",
                    models.JSONField(blank=True, default=dict, null=True),
                ),
                ("uploaded_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("processing_started_at", models.DateTimeField(blank=True, null=True)),
                ("processed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "ordering": ["-uploaded_at"],
            },
        ),
        migrations.AddIndex(
            model_name="document",
            index=models.Index(fields=["status"], name="documents_d_status_5a1e3a_idx"),
        ),
        migrations.AddIndex(
            model_name="document",
            index=models.Index(
                fields=["-uploaded_at"], name="documents_d_uploade_d0f1c1_idx"
            ),
        ),
    ]
