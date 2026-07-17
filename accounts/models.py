from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.Model):
    """Named roles (e.g. 'Town Clerk', 'Councillor', 'Department Head',
    'Records Officer'). Kept as its own model rather than Django's default
    Group so we can attach extra metadata (e.g. can_sign_resolutions)."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    can_approve_workflows = models.BooleanField(default=False)
    can_sign_resolutions = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class User(AbstractUser):
    """Custom user model. Every account belongs to a Department and may hold
    one or more Roles, which together drive permission checks across every
    module (documents, workflows, board meetings, etc.)."""

    department = models.ForeignKey(
        "departments.Department", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="users",
    )
    roles = models.ManyToManyField(Role, blank=True, related_name="users")
    phone_number = models.CharField(max_length=20, blank=True)
    is_department_head = models.BooleanField(default=False)
    is_council_member = models.BooleanField(default=False)  # Councillor / Mayor
    ward = models.CharField(max_length=100, blank=True, help_text="Ward represented, if a Councillor")

    def has_role(self, role_name):
        return self.roles.filter(name__iexact=role_name).exists()

    def __str__(self):
        return self.get_full_name() or self.username
