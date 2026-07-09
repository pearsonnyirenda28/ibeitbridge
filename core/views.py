from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render
from django.contrib.auth import get_user_model
from departments.models import Department
from documents.models import Document
from workflows.models import WorkflowInstance
from board_meetings.models import Meeting, Resolution
from notifications.models import Notification

User = get_user_model()


@login_required
def dashboard(request):
    """Central landing page after login — summarises activity across all
    modules. Each module's app can extend this with its own widget/count."""
    context = {
        "modules": [
            {"name": "Documents", "url": "documents:list", "icon": "file-text"},
            {"name": "Workflows", "url": "workflows:list", "icon": "git-branch"},
            {"name": "Board Meetings", "url": "board_meetings:list", "icon": "users"},
            {"name": "Departments", "url": "departments:list", "icon": "briefcase"},
            {"name": "Notifications", "url": "notifications:list", "icon": "bell"},
        ]
    }
    return render(request, "core/dashboard.html", context)


def home(request):
    if request.user.is_authenticated:
        return dashboard(request)
    return render(request, "core/landing.html")


def _is_admin(user):
    return user.is_authenticated and user.is_superuser


@login_required
@user_passes_test(_is_admin)
def system_overview(request):
    """Admin-only dashboard giving oversight of the whole system: counts
    and recent activity across every module in one place."""
    context = {
        "total_users": User.objects.count(),
        "active_users": User.objects.filter(is_active=True).count(),
        "staff_users": User.objects.filter(is_staff=True).count(),
        "total_departments": Department.objects.filter(is_active=True).count(),
        "total_documents": Document.objects.count(),
        "confidential_documents": Document.objects.filter(is_confidential=True).count(),
        "documents_pending_ocr": Document.objects.filter(ocr_status="pending").count(),
        "workflows_in_progress": WorkflowInstance.objects.filter(status="in_progress").count(),
        "upcoming_meetings": Meeting.objects.filter(status="scheduled").count(),
        "resolutions_passed": Resolution.objects.filter(status="passed").count(),
        "resolutions_pending_ministry": Resolution.objects.filter(
            status="pending_ministry_approval"
        ).count(),
        "unread_notifications": Notification.objects.filter(is_read=False).count(),
        "recent_users": User.objects.order_by("-date_joined")[:5],
        "recent_documents": Document.objects.order_by("-created_at")[:5],
    }
    return render(request, "core/system_overview.html", context)
