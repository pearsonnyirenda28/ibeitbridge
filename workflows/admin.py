from django.contrib import admin
from .models import WorkflowTemplate, WorkflowStep, WorkflowInstance, WorkflowAction


class WorkflowStepInline(admin.TabularInline):
    model = WorkflowStep
    extra = 1


@admin.register(WorkflowTemplate)
class WorkflowTemplateAdmin(admin.ModelAdmin):
    list_display = ("name",)
    inlines = [WorkflowStepInline]


@admin.register(WorkflowInstance)
class WorkflowInstanceAdmin(admin.ModelAdmin):
    list_display = ("template", "document", "current_step", "status", "department")
    list_filter = ("status", "department", "template")


admin.site.register(WorkflowAction)
