from django.contrib import admin
from .models import Department


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "head_of_department", "is_active")
    search_fields = ("name", "code")
    list_filter = ("is_active",)
