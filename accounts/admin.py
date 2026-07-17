from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, Role


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "can_approve_workflows", "can_sign_resolutions")
    search_fields = ("name",)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = (
        "username", "first_name", "last_name", "department",
        "is_department_head", "is_council_member", "is_staff",
    )
    list_filter = ("department", "roles", "is_department_head", "is_council_member")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("iBeitbridge Profile", {
            "fields": (
                "department", "roles", "phone_number",
                "is_department_head", "is_council_member", "ward",
            )
        }),
    )
