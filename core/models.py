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


class TextMemory(models.Model):
    """Predictive text 'memory' — phrases the system has seen before in
    minutes, resolution clauses, and meeting notes, ranked by how often
    they've been used. Shared system-wide (not per-user) deliberately:
    the goal is consistent official phrasing across different
    minute-takers over time ('WHEREAS the Council...', 'THEREFORE BE IT
    RESOLVED...'), not a personal autocomplete profile.

    Populated by core.services.learn_from_text(), called after saving
    the free-text fields that matter (resolution clauses, live meeting
    notes) — see those views for exactly where.
    """

    phrase = models.CharField(max_length=300, unique=True, db_index=True)
    frequency = models.PositiveIntegerField(default=1)
    last_used = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-frequency"]

    def __str__(self):
        return f"{self.phrase} (x{self.frequency})"
