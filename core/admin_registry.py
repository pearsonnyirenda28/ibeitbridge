"""
Admin Console registry — every model here becomes fully manageable
(list/create/edit/delete) from the frontend for superusers, at
/admin-console/<slug>/, with no need to touch Django's /admin/.

Deliberately excluded:
  - Document — the system's rule is view-only, never editable, not even
    by superusers (see documents/views.py + admin.py). Duplication is
    prevented by content-hash; corrections should be a new upload, not
    an edit of an existing record.
  - Notification, WorkflowInstance, WorkflowAction — these are generated
    by the system's own logic (uploads, workflow actions) and shouldn't
    be hand-edited, or the audit trail they represent becomes unreliable.
  - User — has its own richer, purpose-built flow at /accounts/users/
    (password handling, role checkboxes) instead of the generic form here.

To add a new manageable model: import it below and add one entry to
ADMIN_REGISTRY with a unique slug.
"""

from departments.models import Department
from accounts.models import Role
from documents.models import DocumentCategory
from workflows.models import WorkflowTemplate, WorkflowStep
from board_meetings.models import Committee, AgendaItem, Resolution, Vote, Meeting, MeetingAttendance
from core.models import TextMemory

ADMIN_REGISTRY = {
    "departments": {
        "model": Department,
        "label": "Departments",
        "list_fields": ["name", "code", "head_of_department", "is_active"],
        "form_fields": ["name", "code", "description", "head_of_department", "is_active"],
    },
    "roles": {
        "model": Role,
        "label": "Roles",
        "list_fields": ["name", "can_approve_workflows", "can_sign_resolutions"],
        "form_fields": ["name", "description", "can_approve_workflows", "can_sign_resolutions"],
    },
    "committees": {
        "model": Committee,
        "label": "Committees",
        "list_fields": ["name", "chairperson"],
        "form_fields": ["name", "chairperson"],
    },
    "document-categories": {
        "model": DocumentCategory,
        "label": "Document Categories",
        "list_fields": ["name", "parent"],
        "form_fields": ["name", "parent"],
    },
    "workflow-templates": {
        "model": WorkflowTemplate,
        "label": "Workflow Templates",
        "list_fields": ["name", "description"],
        "form_fields": ["name", "description"],
    },
    "workflow-steps": {
        "model": WorkflowStep,
        "label": "Workflow Steps",
        "list_fields": ["template", "order", "name", "required_role"],
        "form_fields": ["template", "order", "name", "required_role"],
    },
    "agenda-items": {
        "model": AgendaItem,
        "label": "Agenda Items",
        "list_fields": ["meeting", "order", "title", "presenter"],
        "form_fields": ["meeting", "order", "title", "presenter", "notes"],
    },
    "resolutions": {
        "model": Resolution,
        "label": "Resolutions",
        "list_fields": ["number", "title", "resolution_type", "status", "meeting"],
        "form_fields": [
            "number", "title", "whereas_clauses", "therefore_clauses", "resolution_type",
            "status", "meeting", "committee", "sponsor", "department", "date_proposed",
            "date_decided", "requires_ministry_approval", "attached_document",
        ],
    },
    "votes": {
        "model": Vote,
        "label": "Votes",
        "list_fields": ["resolution", "member", "choice"],
        "form_fields": ["resolution", "member", "choice"],
    },
    "meetings": {
        "model": Meeting,
        "label": "Meetings",
        "list_fields": ["title", "meeting_type", "scheduled_date", "status", "is_virtual"],
        "form_fields": [
            "title", "meeting_type", "committee", "scheduled_date", "venue",
            "chairperson", "co_chairs", "minute_taker", "status", "minutes_document",
            "is_virtual", "attendees", "minutes_finalized",
        ],
    },
    "meeting-attendance": {
        "model": MeetingAttendance,
        "label": "Meeting Attendance",
        "list_fields": ["meeting", "user", "present", "checked_in_at"],
        "form_fields": ["meeting", "user", "present", "checked_in_at"],
    },
    "text-memory": {
        "model": TextMemory,
        "label": "Predictive Text Memory",
        "list_fields": ["phrase", "frequency", "last_used"],
        "form_fields": ["phrase", "frequency"],
    },
}
