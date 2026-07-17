from django.conf import settings


def branding(request):
    """Injects brand variables into every template so the whole UI can be
    rebranded from settings.py alone, with no template edits required."""
    return {
        "BRAND_NAME": settings.BRAND_NAME,
        "BRAND_SHORT_NAME": settings.BRAND_SHORT_NAME,
        "BRAND_COUNCIL": settings.BRAND_COUNCIL,
        "BRAND_PRIMARY_COLOR": settings.BRAND_PRIMARY_COLOR,
        "BRAND_ACCENT_COLOR": settings.BRAND_ACCENT_COLOR,
        "JITSI_DOMAIN": settings.JITSI_DOMAIN,
        "SESSION_TIMEOUT_SECONDS": settings.SESSION_TIMEOUT_SECONDS,
    }
