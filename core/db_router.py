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


# Tables that must live in ONE place regardless of which database a person
# picked. Django sessions are created/rotated mid-request (login's cycle_key,
# logout's flush) while the chosen alias is active, but saved by the session
# middleware AFTER the alias has been cleared. If the router followed the chosen
# alias, the session row would be created in 'archive' and then updated in
# 'default' -> "Forced update did not affect any rows" -> HTTP 400 on every
# Archive login, and logout would delete from the wrong database, leaving the
# real session row (and any captured cookie) valid.
GLOBAL_APPS = {"sessions"}


class SessionDatabaseRouter:
    def db_for_read(self, model, **hints):
        if model._meta.app_label in GLOBAL_APPS:
            return "default"
        return get_current_db_alias()

    def db_for_write(self, model, **hints):
        if model._meta.app_label in GLOBAL_APPS:
            return "default"
        return get_current_db_alias()

    def allow_relation(self, obj1, obj2, **hints):
        return True

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return True
