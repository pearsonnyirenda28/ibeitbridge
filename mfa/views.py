"""
Three flows live here:

1. ENROLLMENT (mfa_setup, mfa_register_*, mfa_remove_credential) -- already
   logged in, adding a device. Normal @login_required views.

2. SECOND FACTOR (mfa_verify, mfa_authenticate_*) -- runs DURING login, after
   the password passed but BEFORE Django's login(). See accounts/views.py::
   BrandedLoginView.form_valid, which parks the user id in
   session['mfa_pending_user_id']. These views can't use @login_required (no
   authenticated session yet); they check that key instead.

3. PASSKEY LOGIN (passkey_begin, passkey_complete) -- the "Sign in with Face /
   Fingerprint" button: a single username-less step that replaces the password.
   User verification is REQUIRED, so the device's biometric/PIN check is what
   authenticates. The database choice from the login form is posted along
   with the assertion and applied before any lookup.

None of these ever see a face or fingerprint -- the device verifies locally and
returns only a signature.
"""

import json
from django.conf import settings
from django.contrib.auth import get_user_model, login as django_login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import IntegrityError
from django.http import JsonResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie

import webauthn
from webauthn.helpers import options_to_json, base64url_to_bytes

from core.db_router import set_current_db_alias
from .models import WebAuthnCredential
from . import webauthn_utils as wa

User = get_user_model()
VALID_KINDS = {"platform", "security_key"}


# ============================================================ enrollment

@login_required
def mfa_setup(request):
    return render(request, "mfa/setup.html", {
        "credentials": request.user.webauthn_credentials.all(),
        # Shown in the page's Troubleshooting box so an address mismatch -- the
        # most common reason WebAuthn fails -- is visible instead of a vague browser error.
        "expected_origin": wa.origin(request),
        "rp_id": wa.rp_id(request),
    })


@login_required
def mfa_register_begin(request):
    kind = request.GET.get("kind", "platform")
    if kind not in VALID_KINDS:
        kind = "platform"
    options = wa.build_registration_options(request.user, request.user.webauthn_credentials.all(), kind, request=request)
    request.session["mfa_reg_challenge"] = bytes(options.challenge).hex()
    request.session["mfa_reg_kind"] = kind      # remembered server-side; never trust the client for this
    return JsonResponse(json.loads(options_to_json(options)))


@login_required
def mfa_register_complete(request):
    if request.method != "POST":
        return HttpResponseBadRequest()
    challenge_hex = request.session.get("mfa_reg_challenge")
    if not challenge_hex:
        return JsonResponse({"ok": False, "error": "No registration in progress -- refresh and try again."}, status=400)
    kind = request.session.get("mfa_reg_kind", "platform")

    try:
        body = json.loads(request.body)
        label = body.pop("label", "").strip()
        credential = wa.parse_registration_credential(json.dumps(body))
        verification = webauthn.verify_registration_response(
            credential=credential,
            expected_challenge=bytes.fromhex(challenge_hex),
            expected_rp_id=wa.rp_id(request),
            expected_origin=wa.origin(request),
            require_user_verification=(kind == "platform"),
        )
    except Exception as exc:
        return JsonResponse({"ok": False, "error": f"Could not verify device: {exc}"}, status=400)

    # credential_id is globally unique. A browser normally prevents registering the
    # same authenticator twice (excludeCredentials), but a crafted request -- or the
    # same device being claimed by a second account -- must get a clean 400, not a 500.
    already = JsonResponse(
        {"ok": False, "error": "This device is already registered. Remove the existing entry first "
                               "if you want to register it again."},
        status=400,
    )
    if WebAuthnCredential.objects.filter(credential_id=verification.credential_id).exists():
        return already
    try:
        WebAuthnCredential.objects.create(
            user=request.user,
            credential_id=verification.credential_id,
            public_key=verification.credential_public_key,
            sign_count=verification.sign_count,
            kind=kind,
            label=label or ("Built-in biometric" if kind == "platform" else "Security key"),
        )
    except IntegrityError:          # lost a race with a concurrent request
        return already
    request.session.pop("mfa_reg_challenge", None)
    request.session.pop("mfa_reg_kind", None)
    request.session["mfa_enrolled"] = True       # refresh the cached policy flag
    return JsonResponse({"ok": True})


@login_required
def mfa_remove_credential(request, pk):
    credential = get_object_or_404(WebAuthnCredential, pk=pk, user=request.user)
    if request.method == "POST":
        credential.delete()
        request.session["mfa_enrolled"] = request.user.webauthn_credentials.exists()
        messages.success(request, "Security device removed.")
    return redirect("mfa:setup")


# ============================================================ second factor

@ensure_csrf_cookie
def mfa_verify(request):
    if not request.session.get("mfa_pending_user_id"):
        return redirect("accounts:login")
    return render(request, "mfa/verify.html")


def mfa_authenticate_begin(request):
    user_id = request.session.get("mfa_pending_user_id")
    if not user_id:
        return JsonResponse({"error": "No login in progress."}, status=400)
    user = get_object_or_404(User, pk=user_id)
    credentials = list(user.webauthn_credentials.all())
    options = wa.build_authentication_options(
        credentials, user_verification_required=any(c.kind == "platform" for c in credentials), request=request
    )
    request.session["mfa_auth_challenge"] = bytes(options.challenge).hex()
    return JsonResponse(json.loads(options_to_json(options)))


def mfa_authenticate_complete(request):
    if request.method != "POST":
        return HttpResponseBadRequest()
    user_id = request.session.get("mfa_pending_user_id")
    challenge_hex = request.session.get("mfa_auth_challenge")
    if not user_id or not challenge_hex:
        return JsonResponse({"ok": False, "error": "No login in progress -- start again."}, status=400)
    user = get_object_or_404(User, pk=user_id)

    try:
        credential = wa.parse_authentication_credential(request.body.decode("utf-8"))
        stored = WebAuthnCredential.objects.get(user=user, credential_id=base64url_to_bytes(credential.id))
        verification = webauthn.verify_authentication_response(
            credential=credential,
            expected_challenge=bytes.fromhex(challenge_hex),
            expected_rp_id=wa.rp_id(request),
            expected_origin=wa.origin(request),
            credential_public_key=bytes(stored.public_key),
            credential_current_sign_count=stored.sign_count,
            require_user_verification=(stored.kind == "platform"),
        )
    except WebAuthnCredential.DoesNotExist:
        return JsonResponse({"ok": False, "error": "Unrecognized device for this account."}, status=400)
    except Exception as exc:
        return JsonResponse({"ok": False, "error": f"Verification failed: {exc}"}, status=400)

    stored.sign_count = verification.new_sign_count
    stored.last_used_at = timezone.now()
    stored.save(update_fields=["sign_count", "last_used_at"])

    # Both factors passed -- complete the login BrandedLoginView deferred.
    user.backend = "django.contrib.auth.backends.ModelBackend"
    django_login(request, user)
    request.session["db_alias"] = request.session.pop("mfa_pending_db_alias", "default")
    request.session["mfa_enrolled"] = True
    for key in ("mfa_pending_user_id", "mfa_auth_challenge"):
        request.session.pop(key, None)
    return JsonResponse({"ok": True, "redirect": "/dashboard/"})


# ============================================================ passkey login

def passkey_begin(request):
    # Username-less: no allow-list, so no database access is needed here.
    options = wa.build_authentication_options([], user_verification_required=True, request=request)
    request.session["passkey_challenge"] = bytes(options.challenge).hex()
    return JsonResponse(json.loads(options_to_json(options)))


def passkey_complete(request):
    if request.method != "POST":
        return HttpResponseBadRequest()
    challenge_hex = request.session.get("passkey_challenge")
    if not challenge_hex:
        return JsonResponse({"ok": False, "error": "Sign-in expired -- try again."}, status=400)

    try:
        body = json.loads(request.body)
        alias = body.pop("database", "default")
        if alias not in {a for a, _ in settings.DATABASE_CHOICES}:
            alias = "default"
        # Not logged in, so the middleware used 'default'. Apply the database
        # the person picked on the login form BEFORE looking anything up.
        set_current_db_alias(alias)

        credential = wa.parse_authentication_credential(json.dumps(body))
        stored = WebAuthnCredential.objects.select_related("user").get(
            credential_id=base64url_to_bytes(credential.id)
        )
        user = stored.user
        if not user.is_active:
            return JsonResponse({"ok": False, "error": "This account is disabled."}, status=400)
        verification = webauthn.verify_authentication_response(
            credential=credential,
            expected_challenge=bytes.fromhex(challenge_hex),
            expected_rp_id=wa.rp_id(request),
            expected_origin=wa.origin(request),
            credential_public_key=bytes(stored.public_key),
            credential_current_sign_count=stored.sign_count,
            require_user_verification=True,
        )
    except WebAuthnCredential.DoesNotExist:
        return JsonResponse(
            {"ok": False, "error": "No passkey for this device in the selected database. "
                                    "Log in with your password, then add one under Security (MFA)."},
            status=400,
        )
    except Exception as exc:
        return JsonResponse({"ok": False, "error": f"Verification failed: {exc}"}, status=400)

    stored.sign_count = verification.new_sign_count
    stored.last_used_at = timezone.now()
    stored.save(update_fields=["sign_count", "last_used_at"])

    user.backend = "django.contrib.auth.backends.ModelBackend"
    django_login(request, user)
    request.session["db_alias"] = alias
    request.session["mfa_enrolled"] = True
    for key in ("passkey_challenge", "mfa_pending_user_id", "mfa_pending_db_alias", "mfa_auth_challenge"):
        request.session.pop(key, None)
    return JsonResponse({"ok": True, "redirect": "/dashboard/"})
