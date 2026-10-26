"""
WebAuthn (biometric / security-key) support, built on the `webauthn` PyPI
package (py_webauthn).

WebAuthn only works over `localhost` or genuine HTTPS -- a browser rule. Once
deployed, set WEBAUTHN_RP_ID (bare domain) and WEBAUTHN_ORIGIN (https:// URL)
to the real values; the localhost defaults are for development only.
"""

from django.conf import settings
import webauthn
from webauthn.helpers.structs import (
    PublicKeyCredentialDescriptor,
    UserVerificationRequirement,
    AuthenticatorSelectionCriteria,
    AuthenticatorAttachment,
    ResidentKeyRequirement,
)


def rp_id(request=None):
    """Explicit WEBAUTHN_RP_ID wins. Otherwise, only in DEBUG, use the host the
    browser actually reached us on (so a non-8000 port just works)."""
    if getattr(settings, "WEBAUTHN_RP_ID", ""):
        return settings.WEBAUTHN_RP_ID
    if settings.DEBUG and request is not None:
        return request.get_host().split(":")[0]
    return "localhost"


def rp_name():
    return getattr(settings, "WEBAUTHN_RP_NAME", getattr(settings, "BRAND_SHORT_NAME", "iBeitbridge"))


def origin(request=None):
    if getattr(settings, "WEBAUTHN_ORIGIN", ""):
        return settings.WEBAUTHN_ORIGIN
    if settings.DEBUG and request is not None:
        return f"{request.scheme}://{request.get_host()}"
    return "http://localhost:8000"


def build_registration_options(user, existing_credentials, kind="platform", request=None):
    """kind='platform'     -> the device's own biometric/PIN. Registered as a
                              DISCOVERABLE credential (needed for username-less
                              passkey sign-in) with user verification REQUIRED.
       kind='security_key' -> a roaming USB/NFC key."""
    exclude = [PublicKeyCredentialDescriptor(id=bytes(c.credential_id)) for c in existing_credentials]
    if kind == "platform":
        selection = AuthenticatorSelectionCriteria(
            authenticator_attachment=AuthenticatorAttachment.PLATFORM,
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        )
    else:
        selection = AuthenticatorSelectionCriteria(
            authenticator_attachment=AuthenticatorAttachment.CROSS_PLATFORM,
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        )
    return webauthn.generate_registration_options(
        rp_id=rp_id(request),
        rp_name=rp_name(),
        user_id=str(user.id).encode("utf-8"),
        user_name=user.username,
        user_display_name=user.get_full_name() or user.username,
        exclude_credentials=exclude,
        authenticator_selection=selection,
    )


def build_authentication_options(credentials, user_verification_required=False, request=None):
    """credentials=[] builds the username-less (passkey) request: the device
    offers whichever discoverable credential it holds for this site."""
    allow = [PublicKeyCredentialDescriptor(id=bytes(c.credential_id)) for c in credentials]
    return webauthn.generate_authentication_options(
        rp_id=rp_id(request),
        allow_credentials=allow or None,
        user_verification=(
            UserVerificationRequirement.REQUIRED if user_verification_required
            else UserVerificationRequirement.PREFERRED
        ),
    )


# py_webauthn changed its credential-parsing API between 1.x (pydantic
# parse_raw) and 2.x (parse_*_credential_json helpers). Try 2.x, fall back to
# 1.x, so the installed version doesn't have to be guessed.
def parse_registration_credential(json_str):
    try:
        from webauthn.helpers import parse_registration_credential_json
        return parse_registration_credential_json(json_str)
    except ImportError:
        from webauthn.helpers.structs import RegistrationCredential
        return RegistrationCredential.parse_raw(json_str)


def parse_authentication_credential(json_str):
    try:
        from webauthn.helpers import parse_authentication_credential_json
        return parse_authentication_credential_json(json_str)
    except ImportError:
        from webauthn.helpers.structs import AuthenticationCredential
        return AuthenticationCredential.parse_raw(json_str)
