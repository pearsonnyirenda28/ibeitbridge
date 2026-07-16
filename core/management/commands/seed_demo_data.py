"""
Seeds baseline reference data matching Beitbridge Municipality's real
organizational structure, so the system is immediately usable after
`manage.py migrate` instead of starting empty.

Run with: python manage.py seed_demo_data
"""

from datetime import timedelta
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
from departments.models import Department
from accounts.models import Role
from workflows.models import WorkflowTemplate, WorkflowStep
from board_meetings.models import Committee, Meeting, AgendaItem, Resolution

User = get_user_model()

DEPARTMENTS = [
    ("Chamber Secretary", "CHS", "Legal affairs, council minutes, and administration"),
    ("Engineering Services", "ENG", "Roads, sewage networks, and clean water provision"),
    ("Health Services", "HLT", "Municipal clinics, infectious disease control, street cleaning"),
    ("Finance (Treasury)", "FIN", "Rate collection, licensing fees, and budgeting"),
    ("Housing and Community Services", "HCS", "Public housing, parks, markets, and social amenities"),
]

ROLES = [
    ("Town Clerk", True, True),
    ("Mayor", False, False),
    ("Councillor", False, True),
    ("Department Head", True, False),
    ("Records Officer", False, False),
]

COMMITTEES = ["Finance Committee", "Health and Housing Committee", "Environmental Management Committee"]

# Default workflow template so "Start Workflow" has something to select
# right after a fresh install, instead of an empty dropdown.
DEFAULT_WORKFLOW = {
    "name": "Standard Document Approval",
    "description": "Two-step sign-off: Department Head review, then Town Clerk approval.",
    "steps": [
        (1, "Department Head Review", "Department Head"),
        (2, "Town Clerk Approval", "Town Clerk"),
    ],
}


class Command(BaseCommand):
    help = "Seeds Beitbridge Municipality departments, roles, committees, a workflow template, and a sample meeting"

    def handle(self, *args, **options):
        for name, code, desc in DEPARTMENTS:
            dept, created = Department.objects.get_or_create(
                code=code, defaults={"name": name, "description": desc}
            )
            self.stdout.write(f"{'Created' if created else 'Exists'}: {dept}")

        role_objs = {}
        for name, can_approve, can_sign in ROLES:
            role, created = Role.objects.get_or_create(
                name=name,
                defaults={"can_approve_workflows": can_approve, "can_sign_resolutions": can_sign},
            )
            role_objs[name] = role
            self.stdout.write(f"{'Created' if created else 'Exists'}: {role}")

        for name in COMMITTEES:
            committee, created = Committee.objects.get_or_create(name=name)
            self.stdout.write(f"{'Created' if created else 'Exists'}: {committee}")

        template, created = WorkflowTemplate.objects.get_or_create(
            name=DEFAULT_WORKFLOW["name"],
            defaults={"description": DEFAULT_WORKFLOW["description"]},
        )
        self.stdout.write(f"{'Created' if created else 'Exists'}: {template}")
        for order, step_name, role_name in DEFAULT_WORKFLOW["steps"]:
            WorkflowStep.objects.get_or_create(
                template=template, order=order,
                defaults={"name": step_name, "required_role": role_objs[role_name]},
            )

        # A sample meeting + agenda + resolution so there's something to
        # click into immediately — "Run This Meeting" and the Resolution
        # detail page both need at least one real record to demo properly.
        chamber = Department.objects.get(code="CHS")
        finance_committee = Committee.objects.get(name="Finance Committee")

        meeting, created = Meeting.objects.get_or_create(
            title="Ordinary Full Council Meeting",
            defaults={
                "meeting_type": "full_council",
                "scheduled_date": timezone.now() + timedelta(days=7),
                "venue": "Beitbridge Municipal Council Chambers",
                "status": "scheduled",
                "is_virtual": True,
            },
        )
        self.stdout.write(f"{'Created' if created else 'Exists'}: {meeting}")

        if created:
            AgendaItem.objects.create(meeting=meeting, order=1, title="Confirmation of previous minutes")
            AgendaItem.objects.create(meeting=meeting, order=2, title="Finance Committee report")
            AgendaItem.objects.create(meeting=meeting, order=3, title="Water infrastructure budget resolution")

        resolution, created = Resolution.objects.get_or_create(
            number="RES-2026-001",
            defaults={
                "title": "Approval of Water Infrastructure Maintenance Budget",
                "whereas_clauses": (
                    "WHEREAS the Engineering Services Department has identified urgent "
                    "maintenance needs on the municipal water reticulation network; and\n"
                    "WHEREAS funds must be allocated to prevent further service disruption,"
                ),
                "therefore_clauses": (
                    "THEREFORE BE IT RESOLVED that the Council approves the allocation of "
                    "funds for emergency water infrastructure maintenance as recommended by "
                    "the Finance Committee."
                ),
                "resolution_type": "administrative",
                "status": "draft",
                "meeting": meeting,
                "committee": finance_committee,
                "department": chamber,
                "date_proposed": timezone.now().date(),
                "requires_ministry_approval": True,
            },
        )
        self.stdout.write(f"{'Created' if created else 'Exists'}: {resolution}")

        self.stdout.write(self.style.SUCCESS("Beitbridge Municipality reference data seeded."))
        self.stdout.write(self.style.WARNING(
            "Note: the sample Resolution has no sponsor assigned yet — assign one via "
            "the Admin Console once you've created some users (e.g. a Councillor)."
        ))
