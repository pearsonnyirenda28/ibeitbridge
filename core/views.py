from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django import forms
from django.db.models import ProtectedError
from django.contrib.auth import get_user_model
from django.conf import settings
from django.http import JsonResponse, HttpResponse
from departments.models import Department
from documents.models import Document
from workflows.models import WorkflowInstance
from board_meetings.models import Meeting, Resolution
from notifications.models import Notification
from .admin_registry import ADMIN_REGISTRY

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
            {"name": "Resolutions", "url": "board_meetings:resolution_list", "icon": "file-text"},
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


def _display_value(obj, field_name):
    """Renders a field's value for the generic list table — uses
    get_FOO_display() for choice fields so raw DB values like 'in_progress'
    show as 'In Progress', otherwise falls back to the field's __str__."""
    field = obj._meta.get_field(field_name)
    if getattr(field, "choices", None):
        return getattr(obj, f"get_{field_name}_display")()
    return getattr(obj, field_name)


@login_required
@user_passes_test(_is_admin)
def admin_console(request):
    """Landing page listing every model superusers can manage from the
    frontend — the whole point being nobody needs Django's /admin/ for
    day-to-day configuration anymore."""
    entries = []
    for slug, entry in ADMIN_REGISTRY.items():
        entries.append({
            "slug": slug, "label": entry["label"], "count": entry["model"].objects.count(),
        })
    return render(request, "core/admin_console.html", {"entries": entries})


@login_required
@user_passes_test(_is_admin)
def admin_model_list(request, model_slug):
    entry = ADMIN_REGISTRY.get(model_slug)
    if not entry:
        messages.error(request, "Unknown admin section.")
        return redirect("core:admin_console")

    objects = entry["model"].objects.all()
    headers = [f.replace("_", " ").title() for f in entry["list_fields"]]
    rows = [
        {"pk": obj.pk, "values": [_display_value(obj, f) for f in entry["list_fields"]]}
        for obj in objects
    ]
    return render(request, "core/admin_model_list.html", {
        "entry": entry, "slug": model_slug, "headers": headers, "rows": rows,
    })


@login_required
@user_passes_test(_is_admin)
def admin_model_create(request, model_slug):
    entry = ADMIN_REGISTRY.get(model_slug)
    if not entry:
        messages.error(request, "Unknown admin section.")
        return redirect("core:admin_console")

    form_class = forms.modelform_factory(entry["model"], fields=entry["form_fields"])
    if request.method == "POST":
        form = form_class(request.POST)
        if form.is_valid():
            instance = form.save(commit=False)
            if hasattr(instance, "created_by_id"):
                instance.created_by = request.user
            instance.save()
            if hasattr(form, "save_m2m"):
                form.save_m2m()
            messages.success(request, f"{entry['label']} entry created.")
            return redirect("core:admin_model_list", model_slug=model_slug)
    else:
        form = form_class()
    return render(request, "core/admin_model_form.html", {
        "entry": entry, "slug": model_slug, "form": form, "mode": "create",
    })


@login_required
@user_passes_test(_is_admin)
def admin_model_edit(request, model_slug, pk):
    entry = ADMIN_REGISTRY.get(model_slug)
    if not entry:
        messages.error(request, "Unknown admin section.")
        return redirect("core:admin_console")

    obj = get_object_or_404(entry["model"], pk=pk)
    form_class = forms.modelform_factory(entry["model"], fields=entry["form_fields"])
    if request.method == "POST":
        form = form_class(request.POST, instance=obj)
        if form.is_valid():
            form.save()
            messages.success(request, f"{entry['label']} entry updated.")
            return redirect("core:admin_model_list", model_slug=model_slug)
    else:
        form = form_class(instance=obj)
    return render(request, "core/admin_model_form.html", {
        "entry": entry, "slug": model_slug, "form": form, "mode": "edit", "obj": obj,
    })


@login_required
@user_passes_test(_is_admin)
def admin_model_delete(request, model_slug, pk):
    entry = ADMIN_REGISTRY.get(model_slug)
    if not entry:
        messages.error(request, "Unknown admin section.")
        return redirect("core:admin_console")

    obj = get_object_or_404(entry["model"], pk=pk)
    if request.method == "POST":
        try:
            obj.delete()
            messages.success(request, f"{entry['label']} entry deleted.")
        except ProtectedError:
            messages.error(
                request,
                f"Can't delete this — other records (documents, resolutions, etc.) "
                "still reference it. Remove those references first.",
            )
        return redirect("core:admin_model_list", model_slug=model_slug)
    return render(request, "core/admin_model_confirm_delete.html", {
        "entry": entry, "slug": model_slug, "obj": obj,
    })


def web_manifest(request):
    """Web App Manifest — served dynamically (not a static file) so it
    picks up BRAND_* settings automatically if the system is ever
    rebranded, same as every template does via the context processor."""
    manifest = {
        "id": "/",
        "name": settings.BRAND_NAME,
        "short_name": settings.BRAND_SHORT_NAME,
        "description": f"{settings.BRAND_COUNCIL} document management, workflows, and board meetings.",
        "start_url": "/dashboard/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait-primary",
        "background_color": "#f5f7f6",
        "theme_color": settings.BRAND_PRIMARY_COLOR,
        "icons": [
            {"src": "/static/img/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/static/img/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/static/img/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    return JsonResponse(manifest, content_type="application/manifest+json")


def service_worker(request):
    """Served at /sw.js (root scope) rather than under /static/, so its
    default scope covers the whole site without needing a
    Service-Worker-Allowed header.

    Deliberately conservative: only the static app shell (CSS, logo,
    manifest) is cached for offline resilience. Documents, meetings,
    resolutions, and notifications are NEVER cached — serving stale
    municipal records offline would be worse than no offline support,
    and this is an authenticated system where cached HTML could leak
    between users on a shared device.
    """
    js = """
const CACHE_NAME = "ibeitbridge-shell-v1";
const SHELL_ASSETS = [
    "/static/css/base.css",
    "/static/img/logo.png",
    "/static/img/icon-192.png",
    "/static/img/icon-512.png",
    "/offline/",
];

self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS))
    );
    self.skipWaiting();
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys().then((names) =>
            Promise.all(names.filter((n) => n !== CACHE_NAME).map((n) => caches.delete(n)))
        )
    );
    self.clients.claim();
});

self.addEventListener("fetch", (event) => {
    const req = event.request;

    // Page navigations: always go to the network first (this is a live
    // system, not something to serve stale) and only fall back to the
    // offline page if there's truly no connection.
    if (req.mode === "navigate") {
        event.respondWith(
            fetch(req).catch(() => caches.match("/offline/"))
        );
        return;
    }

    // Static shell assets only: cache-first for speed, network fallback.
    if (SHELL_ASSETS.some((asset) => req.url.endsWith(asset))) {
        event.respondWith(
            caches.match(req).then((cached) => cached || fetch(req))
        );
    }
    // Everything else (API-like requests, dynamic pages, media) is left
    // to the network entirely — not intercepted, not cached.
});
"""
    return HttpResponse(js, content_type="application/javascript")


def offline_page(request):
    """Shown by the service worker when a navigation fails with no
    network connection. Publicly accessible (no @login_required) since
    a logged-out, offline browser still needs somewhere to land."""
    return render(request, "core/offline.html")


@login_required
@user_passes_test(_is_admin)
def about_system(request):
    """Static info page — what iBeitbridge is, what it's built on, and
    what it's for. Lives in the Admin Console since that's where a
    superuser would look for this, but the content itself is just a
    template, not per-request data."""
    return render(request, "core/about_system.html")


@login_required
@user_passes_test(_is_admin)
def how_to_use(request):
    """Step-by-step usage guide covering every module — the practical
    counterpart to about_system's high-level overview."""
    return render(request, "core/how_to_use.html")


@login_required
@login_required
def predict_text(request):
    """Polled by the predictive-text JS (see static/js/predictive-text.js)
    as someone types in a minutes/notes/resolution-clause textarea.
    Returns remembered phrases starting with whatever's currently being
    typed, most-used first."""
    from .services import suggest_completions
    query = request.GET.get("q", "")
    return JsonResponse({"suggestions": suggest_completions(query)})


@login_required
def session_ping(request):
    """Called only when the user explicitly clicks 'Stay logged in' on
    the inactivity warning modal — refreshes the server-side session
    (SESSION_SAVE_EVERY_REQUEST=True means just hitting this view does
    it). Deliberately NOT called by any background polling, or it would
    defeat the point of an inactivity timeout."""
    return JsonResponse({"ok": True})
