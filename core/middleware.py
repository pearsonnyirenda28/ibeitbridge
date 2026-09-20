from django.conf import settings
from .db_router import set_current_db_alias, clear_current_db_alias


class DatabaseSwitchMiddleware:
    """Reads the database alias chosen at login (session) and makes it
    available to SessionDatabaseRouter for this request only."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.valid_aliases = {
            alias for alias, _ in getattr(settings, "DATABASE_CHOICES", [("default", "Production")])
        }

    def __call__(self, request):
        alias = "default"
        if hasattr(request, "session"):
            alias = request.session.get("db_alias", "default")
        if alias not in self.valid_aliases:
            alias = "default"
        set_current_db_alias(alias)
        try:
            response = self.get_response(request)
        finally:
            clear_current_db_alias()
        return response
