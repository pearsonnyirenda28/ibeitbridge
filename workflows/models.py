from django.db import models
from core.models import TimeStampedModel


class WorkflowTemplate(models.Model):
    """Defines a reusable approval chain, e.g. 'Invoice Approval',
    'Leave Request', 'Tender Approval'. Steps are ordered and each requires
    a specific Role to act on it."""

    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class WorkflowStep(models.Model):
    template = models.ForeignKey(WorkflowTemplate, on_delete=models.CASCADE, related_name="steps")
    order = models.PositiveIntegerField()
    name = models.CharField(max_length=150)
    required_role = models.ForeignKey("accounts.Role", on_delete=models.PROTECT)

    class Meta:
        ordering = ["order"]
        unique_together = ("template", "order")

    def __str__(self):
        return f"{self.template.name} — Step {self.order}: {self.name}"


class WorkflowInstance(TimeStampedModel):
    """A single running instance of a workflow attached to a Document
    (e.g. this specific invoice is going through Invoice Approval)."""

    STATUS = [
        ("in_progress", "In Progress"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("cancelled", "Cancelled"),
    ]

    template = models.ForeignKey(WorkflowTemplate, on_delete=models.PROTECT, related_name="instances")
    document = models.ForeignKey(
        "documents.Document", on_delete=models.CASCADE, related_name="workflow_instances"
    )
    current_step = models.ForeignKey(
        WorkflowStep, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    status = models.CharField(max_length=20, choices=STATUS, default="in_progress")
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT)

    def __str__(self):
        return f"{self.template.name} for {self.document.title} [{self.status}]"


class WorkflowAction(TimeStampedModel):
    """Audit trail — every approve/reject/comment action taken on an
    instance, by whom, and when."""

    ACTION_CHOICES = [
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("commented", "Commented"),
    ]

    instance = models.ForeignKey(WorkflowInstance, on_delete=models.CASCADE, related_name="actions")
    step = models.ForeignKey(WorkflowStep, on_delete=models.PROTECT)
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    comment = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]
