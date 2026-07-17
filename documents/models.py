from django.db import models
from core.models import TimeStampedModel


class DocumentCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="children"
    )

    class Meta:
        verbose_name_plural = "Document categories"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Document(TimeStampedModel):
    """Core record for every uploaded file. OCR text lives in a separate
    OCRResult (one-to-one) so uploads aren't blocked waiting on OCR — see
    the ocr app, which processes this asynchronously via Celery."""

    OCR_STATUS = [
        ("not_required", "Not Required"),
        ("pending", "Pending"),
        ("processing", "Processing"),
        ("completed", "Completed"),
        ("failed", "Failed"),
    ]

    title = models.CharField(max_length=255)
    file = models.FileField(upload_to="documents/%Y/%m/")
    content_hash = models.CharField(
        max_length=64, blank=True, db_index=True,
        help_text="SHA-256 of the file content, used to block duplicate uploads",
    )
    category = models.ForeignKey(
        DocumentCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name="documents"
    )
    department = models.ForeignKey(
        "departments.Department", on_delete=models.PROTECT, related_name="documents"
    )
    description = models.TextField(blank=True)
    ocr_status = models.CharField(max_length=20, choices=OCR_STATUS, default="pending")
    is_confidential = models.BooleanField(
        default=False, help_text="Restricts visibility to department + admins only"
    )
    version = models.PositiveIntegerField(default=1)
    previous_version = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="next_versions"
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} (v{self.version})"
