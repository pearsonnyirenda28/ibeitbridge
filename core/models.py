import uuid
from django.db import models


class TimeStampedModel(models.Model):
    """Abstract base model — every SIDMS/iBeitbridge record inherits this
    so we get consistent audit fields (who/when) across all modules."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        "accounts.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )

    class Meta:
        abstract = True
