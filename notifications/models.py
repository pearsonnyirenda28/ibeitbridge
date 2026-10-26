from django.db import models


class Notification(models.Model):
    """In-app notification, optionally mirrored to email via Celery task
    (see notifications/tasks.py). Generic enough to be triggered by any
    module: workflow step assigned, resolution passed, document shared,
    OCR/AI processing complete, etc."""

    CATEGORY = [
        ("workflow", "Workflow"),
        ("board_meeting", "Board Meeting"),
        ("document", "Document"),
        ("ai_ocr", "AI / OCR"),
        ("system", "System"),
    ]

    recipient = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="notifications"
    )
    category = models.CharField(max_length=20, choices=CATEGORY, default="system")
    title = models.CharField(max_length=255)
    message = models.TextField()
    link = models.CharField(max_length=500, blank=True, help_text="Relative URL to the related object")
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read"]),
            models.Index(fields=["recipient", "-created_at"]),
        ]

    def __str__(self):
        return f"{self.title} → {self.recipient}"
