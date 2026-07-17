from django.db import models
from core.models import TimeStampedModel


class Department(TimeStampedModel):
    """Maps directly onto Beitbridge Municipality's administrative wing:
    Chamber Secretary, Engineering Services, Health Services, Finance
    (Treasury), Housing & Community Services, plus any others council adds."""

    name = models.CharField(max_length=150, unique=True)
    code = models.CharField(max_length=20, unique=True, help_text="Short code, e.g. ENG, FIN, HLT")
    description = models.TextField(blank=True)
    head_of_department = models.ForeignKey(
        "accounts.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="headed_department",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
