from django.db import models
from core.models import TimeStampedModel
from simple_history.models import HistoricalRecords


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
    original_size = models.PositiveBigIntegerField(
        null=True, blank=True,
        help_text="Size in bytes of the file as uploaded, before compression (blank for older records)",
    )
    ocr_status = models.CharField(max_length=20, choices=OCR_STATUS, default="pending")
    is_confidential = models.BooleanField(
        default=False, help_text="Restricts visibility to department + admins only"
    )
    version = models.PositiveIntegerField(default=1)
    previous_version = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="next_versions"
    )
    history = HistoricalRecords()

    @property
    def stored_size(self):
        try:
            return self.file.size
        except (OSError, ValueError):
            return None

    @property
    def bytes_saved(self):
        stored = self.stored_size
        if self.original_size and stored is not None and stored < self.original_size:
            return self.original_size - stored
        return 0

    @property
    def savings_percent(self):
        return round(100 * self.bytes_saved / self.original_size) if self.bytes_saved else 0

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["department", "is_confidential"]),
            models.Index(fields=["ocr_status"]),
        ]

    def __str__(self):
        return f"{self.title} (v{self.version})"
