import logging

from django.db import DatabaseError, connections, router

logger = logging.getLogger(__name__)


def mfa_table_missing():
    """True only if the MFA table genuinely doesn't exist in the active database
    (i.e. `migrate` was never run there) -- as opposed to any other DB failure."""
    from .models import WebAuthnCredential
    try:
        alias = router.db_for_read(WebAuthnCredential)
        return WebAuthnCredential._meta.db_table not in connections[alias].introspection.table_names()
    except DatabaseError:
        return False


def user_has_mfa(user, request=None):
    """Does this user have a registered device?

    Failure mode matters here. Login calls this after EVERY correct password,
    so if the migration for the MFA table was never applied (easy to forget
    for the Archive database) the query used to raise and make signing in
    impossible for everyone. A missing table provably means nobody has enrolled,
    so that case is treated as "no second factor" (loudly logged, and flagged
    to the page so staff see a banner). ANY OTHER database error still raises:
    failing open on a transient error would silently skip MFA for someone who
    has it.
    """
    try:
        return user.webauthn_credentials.exists()
    except DatabaseError:
        if mfa_table_missing():
            logger.error("MFA table is missing in this database -- run `manage.py migrate` "
                         "(and `migrate --database=archive`). Signing in without a second step.")
            if request is not None:
                request._mfa_table_missing = True
            return False
        raise
