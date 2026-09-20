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
    }
