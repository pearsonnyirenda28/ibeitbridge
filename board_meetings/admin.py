from django.contrib import admin
from .models import Committee, Meeting, AgendaItem, Resolution, Vote


class AgendaItemInline(admin.TabularInline):
    model = AgendaItem
    extra = 1


@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ("title", "meeting_type", "scheduled_date", "chairperson", "status")
    list_filter = ("meeting_type", "status", "committee")
    inlines = [AgendaItemInline]


@admin.register(Committee)
class CommitteeAdmin(admin.ModelAdmin):
    list_display = ("name", "chairperson")


class VoteInline(admin.TabularInline):
    model = Vote
    extra = 0


@admin.register(Resolution)
class ResolutionAdmin(admin.ModelAdmin):
    list_display = (
        "number", "title", "resolution_type", "status",
        "meeting", "department", "date_proposed", "requires_ministry_approval",
    )
    list_filter = ("resolution_type", "status", "department", "requires_ministry_approval")
    search_fields = ("number", "title", "whereas_clauses", "therefore_clauses")
    inlines = [VoteInline]
