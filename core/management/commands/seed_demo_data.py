"""
Seeds baseline reference data matching Beitbridge Municipality's real
organizational structure, so the system is immediately usable after
`manage.py migrate` instead of starting empty.

Run with: python manage.py seed_demo_data
"""

from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from departments.models import Department
from accounts.models import Role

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


class Command(BaseCommand):
    help = "Seeds Beitbridge Municipality departments and roles"

    def handle(self, *args, **options):
        for name, code, desc in DEPARTMENTS:
            dept, created = Department.objects.get_or_create(
                code=code, defaults={"name": name, "description": desc}
            )
            self.stdout.write(f"{'Created' if created else 'Exists'}: {dept}")

        for name, can_approve, can_sign in ROLES:
            role, created = Role.objects.get_or_create(
                name=name,
                defaults={"can_approve_workflows": can_approve, "can_sign_resolutions": can_sign},
            )
            self.stdout.write(f"{'Created' if created else 'Exists'}: {role}")

        self.stdout.write(self.style.SUCCESS("Beitbridge Municipality reference data seeded."))
