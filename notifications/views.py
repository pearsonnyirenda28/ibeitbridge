from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from .models import Notification


@login_required
def notification_list(request):
    notifications = Notification.objects.filter(recipient=request.user)
    return render(request, "notifications/list.html", {"notifications": notifications})


@login_required
def notification_mark_read(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if request.method == "POST":
        notification.is_read = True
        notification.save(update_fields=["is_read"])
        if notification.link:
            return redirect(notification.link)
    return redirect("notifications:list")


@login_required
def notification_mark_all_read(request):
    if request.method == "POST":
        Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    return redirect("notifications:list")


@login_required
def notifications_unread_json(request):
    """Polled by the nav bell every ~20s to update the badge/dropdown and
    detect newly-arrived notifications (for the sound + browser push)."""
    qs = Notification.objects.filter(recipient=request.user).order_by("-created_at")[:8]
    items = [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "category": n.get_category_display(),
            "link": n.link,
            "is_read": n.is_read,
            "created_at": n.created_at.strftime("%Y-%m-%d %H:%M"),
        }
        for n in qs
    ]
    unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
    return JsonResponse({"count": unread_count, "items": items})


@login_required
def notification_mark_read_json(request, pk):
    """AJAX-friendly mark-read used by the dropdown (which is populated by
    JS, not server-rendered, so it needs a JSON response, not a redirect)."""
    if request.method != "POST":
        return JsonResponse({"ok": False}, status=405)
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notification.is_read = True
    notification.save(update_fields=["is_read"])
    return JsonResponse({"ok": True, "link": notification.link})
