from django.conf import settings
from django.middleware.gzip import GZipMiddleware
from .db_router import set_current_db_alias, clear_current_db_alias


class DatabaseSwitchMiddleware:
    """Reads the database alias chosen at login (stored in the session) and
    makes it available to SessionDatabaseRouter for this request only.
    Cleared afterwards so state never leaks between requests handled by the
    same worker thread."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.valid_aliases = {
            alias for alias, _ in getattr(settings, "DATABASE_CHOICES", [("default", "Production")])
        }

    def __call__(self, request):
        alias = "default"
        if hasattr(request, "session"):
            # Mid-MFA (first factor passed, second pending) the user isn't
            # logged in yet, so 'db_alias' isn't in the session -- only
            # 'mfa_pending_db_alias' is. The MFA views MUST query the same
            # database the first factor was verified against, or a lookup
            # like User(pk=<pending id>) could resolve to a DIFFERENT person
            # who shares that primary key in the default database.
            if request.session.get("mfa_pending_user_id") and request.session.get("mfa_pending_db_alias"):
                alias = request.session["mfa_pending_db_alias"]
            else:
                alias = request.session.get("db_alias", "default")
        if alias not in self.valid_aliases:
            alias = "default"
        set_current_db_alias(alias)
        try:
            response = self.get_response(request)
        finally:
            clear_current_db_alias()
        return response


class SlidingSessionMiddleware:
    """Extends the session's expiry on REAL requests only.

    With SESSION_SAVE_EVERY_REQUEST=True every request -- including the
    notification bell's 20-second background poll -- rewrote the session in
    the database AND pushed its expiry forward, so an open-but-abandoned tab
    could never time out server-side. Here, ordinary requests mark the
    session modified (so it's saved and the expiry slides), while the
    passive paths below touch nothing.
    """

    PASSIVE_PATHS = ("/notifications/unread.json", "/sw.js", "/manifest.json", "/offline/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        session = getattr(request, "session", None)
        if session is not None and session.session_key and request.path not in self.PASSIVE_PATHS:
            session.modified = True
        return response


class SelectiveGZipMiddleware(GZipMiddleware):
    """Gzip for text-like responses only. Django's stock middleware also
    compresses PDFs/images (already compressed -- wasted CPU) and drops
    Content-Length on streamed files, which the document viewer serves."""

    COMPRESSIBLE = (
        "text/", "application/json", "application/javascript",
        "application/manifest+json", "image/svg+xml",
    )

    def process_response(self, request, response):
        if not response.get("Content-Type", "").startswith(self.COMPRESSIBLE):
            return response
        return super().process_response(request, response)
