"""
Routes ORM queries to whichever database the current request/thread has
selected -- see core/middleware.py for how that gets set per-request,
and accounts/views.py::BrandedLoginView for why it must also be set
BEFORE authenticate() runs during login, not just after.
"""

import threading

_local = threading.local()


def set_current_db_alias(alias):
    _local.db_alias = alias


def get_current_db_alias():
    return getattr(_local, "db_alias", "default")


def clear_current_db_alias():
    if hasattr(_local, "db_alias"):
        del _local.db_alias


class SessionDatabaseRouter:
    def db_for_read(self, model, **hints):
        return get_current_db_alias()

    def db_for_write(self, model, **hints):
        return get_current_db_alias()

    def allow_relation(self, obj1, obj2, **hints):
        return True

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return True
