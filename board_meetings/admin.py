from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin
from .models import Committee, Meeting, AgendaItem, Resolution, Vote, MeetingAttendance


class AgendaItemInline(admin.TabularInline):
    model = AgendaItem
    extra = 1


class AttendanceInline(admin.TabularInline):
    model = MeetingAttendance
    extra = 0


@admin.register(Meeting)
class MeetingAdmin(SimpleHistoryAdmin):
    list_display = ("title", "meeting_type", "scheduled_date", "chairperson", "status", "is_virtual")
    list_filter = ("meeting_type", "status", "committee", "is_virtual")
    inlines = [AgendaItemInline, AttendanceInline]
    readonly_fields = ("passcode",)


@admin.register(Committee)
class CommitteeAdmin(admin.ModelAdmin):
    list_display = ("name", "chairperson")


class VoteInline(admin.TabularInline):
    model = Vote
    extra = 0


@admin.register(Resolution)
class ResolutionAdmin(SimpleHistoryAdmin):
    list_display = (
        "number", "title", "resolution_type", "status",
        "meeting", "department", "date_proposed", "requires_ministry_approval",
    )
    list_filter = ("resolution_type", "status", "department", "requires_ministry_approval")
    search_fields = ("number", "title", "whereas_clauses", "therefore_clauses")
    inlines = [VoteInline]


@admin.register(MeetingAttendance)
class MeetingAttendanceAdmin(admin.ModelAdmin):
    list_display = ("meeting", "user", "present", "checked_in_at")
    list_filter = ("present", "meeting")
