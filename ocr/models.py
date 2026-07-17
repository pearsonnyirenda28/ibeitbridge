from django.db import models


class OCRResult(models.Model):
    """One-to-one with Document. extracted_text is indexed for Postgres
    full-text search in production (see README for SearchVectorField setup)."""

    document = models.OneToOneField(
        "documents.Document", on_delete=models.CASCADE, related_name="ocr_result"
    )
    extracted_text = models.TextField(blank=True)
    confidence_score = models.FloatField(null=True, blank=True)
    engine_used = models.CharField(
        max_length=50, default="google_ai_studio",
        help_text="AI engine used, e.g. google_ai_studio (Gemini)",
    )
    summary = models.TextField(
        blank=True, help_text="Optional short AI-generated summary of the document"
    )
    error = models.TextField(
        blank=True, help_text="Stores the failure reason if AI/OCR processing failed"
    )
    processed_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"OCR result for {self.document.title}"
