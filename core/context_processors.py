from django.conf import settings


def branding(request):
    """Injects brand variables into every template so the whole UI can be
    rebranded from settings.py alone, with no template edits required."""
    db_alias = "default"
    if hasattr(request, "session"):
        db_alias = request.session.get("db_alias", "default")
    db_labels = dict(settings.DATABASE_CHOICES)
    return {
        "BRAND_NAME": settings.BRAND_NAME,
        "BRAND_SHORT_NAME": settings.BRAND_SHORT_NAME,
        "BRAND_COUNCIL": settings.BRAND_COUNCIL,
        "BRAND_PRIMARY_COLOR": settings.BRAND_PRIMARY_COLOR,
        "BRAND_ACCENT_COLOR": settings.BRAND_ACCENT_COLOR,
        "JITSI_DOMAIN": settings.JITSI_DOMAIN,
        "SESSION_TIMEOUT_SECONDS": settings.SESSION_TIMEOUT_SECONDS,
        "CURRENT_DB_LABEL": db_labels.get(db_alias, db_alias),
        "CURRENT_DB_IS_DEFAULT": db_alias == "default",
        "MFA_REMINDER": _needs_mfa_reminder(request),
        "MFA_TABLE_MISSING": getattr(request, "_mfa_table_missing", False),   # must stay AFTER MFA_REMINDER
    }


def _needs_mfa_reminder(request):
    """The soft MFA policy: staff and superusers are expected to enroll a
    security device. Shows a persistent reminder banner until they do --
    not a hard block on login (see MFA_REQUIRED_FOR_STAFF in settings.py
    for why that's deliberate)."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return False
    if not getattr(settings, "MFA_REQUIRED_FOR_STAFF", False):
        return False
    if not (user.is_staff or user.is_superuser):
        return False
    # Cached in the session: this runs on every page for staff/superusers
    # and enrollment status almost never changes (the MFA views refresh
    # the cached value when a device is added/removed).
    enrolled = request.session.get("mfa_enrolled")
    if enrolled is None:
        from mfa.utils import user_has_mfa
        enrolled = user_has_mfa(user, request)
        if getattr(request, "_mfa_table_missing", False):
            return False        # nothing to remind about; the banner explains the real problem
        request.session["mfa_enrolled"] = enrolled
    return not enrolled
