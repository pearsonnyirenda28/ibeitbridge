"""
Automated MFA tests -- run with:   python manage.py test mfa

They drive the real views with a SOFTWARE authenticator (real P-256 keys, real
CBOR/COSE, real signatures), so they exercise exactly what a browser's
navigator.credentials would send, on whatever Django / `webauthn` versions are
installed on THIS machine. If MFA misbehaves for you, run these first: a pass
means the server side is fine and the problem is the browser/address/device;
a failure shows which step breaks and why.

What they can't cover: the browser's own prompt (Windows Hello / Face ID).
"""
import base64
import hashlib
import json
import os
import struct

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.test import Client, TestCase, override_settings

from .models import WebAuthnCredential

User = get_user_model()
ORIGIN = "http://localhost:8000"
PW = "Sup3r-secret-pw-91"


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


class SoftAuthenticator:
    def __init__(self, uv=True):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(32)
        self.sign_count = 0
        self.uv = uv

    def create(self, opts, origin=ORIGIN):
        client = json.dumps({"type": "webauthn.create", "challenge": opts["challenge"],
                             "origin": origin, "crossOrigin": False}).encode()
        n = self.key.public_key().public_numbers()
        cose = {1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")}
        flags = 0x01 | (0x04 if self.uv else 0) | 0x40
        auth = (hashlib.sha256(opts["rp"]["id"].encode()).digest() + bytes([flags]) + struct.pack(">I", 0)
                + bytes(16) + struct.pack(">H", len(self.cred_id)) + self.cred_id + cbor2.dumps(cose))
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth})
        return {"id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64u(client), "attestationObject": b64u(att)}}

    def get(self, opts, user_handle=None, origin=ORIGIN, challenge=None):
        client = json.dumps({"type": "webauthn.get", "challenge": challenge or opts["challenge"],
                             "origin": origin, "crossOrigin": False}).encode()
        self.sign_count += 1
        auth = (hashlib.sha256(opts["rpId"].encode()).digest()
                + bytes([0x01 | (0x04 if self.uv else 0)]) + struct.pack(">I", self.sign_count))
        sig = self.key.sign(auth + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64u(client), "authenticatorData": b64u(auth),
                             "signature": b64u(sig), "userHandle": b64u(user_handle) if user_handle else None}}


class Browser:
    """A test client that behaves like a browser: CSRF enforced, token sent from the cookie."""
    def __init__(self):
        self.c = Client(enforce_csrf_checks=True)

    def csrf(self):
        return self.c.cookies["csrftoken"].value if "csrftoken" in self.c.cookies else ""

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post_json(self, url, payload, **kw):
        return self.c.post(url, json.dumps(payload), content_type="application/json",
                           HTTP_X_CSRFTOKEN=self.csrf(), **kw)

    def login(self, username, password, db="default"):
        self.c.get("/accounts/login/")
        return self.c.post("/accounts/login/", {"username": username, "password": password,
                                                "database": db, "csrfmiddlewaretoken": self.csrf()})

    def logout(self):
        self.c.post("/accounts/logout/", {"csrfmiddlewaretoken": self.csrf()})

    def is_authed(self):
        return self.c.get("/dashboard/").status_code == 200

    def enroll(self, device, kind="platform", label="Laptop"):
        opts = self.get(f"/mfa/setup/register/begin/?kind={kind}").json()
        payload = device.create(opts)
        payload["label"] = label
        return self.post_json("/mfa/setup/register/complete/", payload)


@override_settings(WEBAUTHN_RP_ID="localhost", WEBAUTHN_ORIGIN=ORIGIN)
class MfaFlowTests(TestCase):
    databases = {"default", "archive"}

    def setUp(self):
        self.alice = User.objects.create_user("alice", password=PW, is_staff=True)
        self.uh = str(self.alice.id).encode()
        self.browser, self.device = Browser(), SoftAuthenticator()

    def _enrolled_alice(self):
        self.assertEqual(self.browser.login("alice", PW).status_code, 302)
        r = self.browser.enroll(self.device)
        self.assertTrue(r.json()["ok"], r.content)
        self.browser.logout()

    def test_login_without_device_is_a_normal_login(self):
        r = self.browser.login("alice", PW)
        self.assertIn("/dashboard/", r["Location"])
        self.assertTrue(self.browser.is_authed())

    def test_enrolment_registers_a_discoverable_uv_required_credential(self):
        self.browser.login("alice", PW)
        opts = self.browser.get("/mfa/setup/register/begin/?kind=platform").json()
        sel = opts["authenticatorSelection"]
        self.assertEqual((sel["residentKey"], sel["userVerification"], sel["authenticatorAttachment"]),
                         ("required", "required", "platform"))
        payload = self.device.create(opts)
        payload["label"] = "Test laptop"
        self.assertTrue(self.browser.post_json("/mfa/setup/register/complete/", payload).json()["ok"])
        cred = WebAuthnCredential.objects.get(user=self.alice)
        self.assertEqual((cred.kind, cred.label), ("platform", "Test laptop"))

    def test_password_then_device_second_factor(self):
        self._enrolled_alice()
        r = self.browser.login("alice", PW)
        self.assertIn("/mfa/verify/", r["Location"])
        self.assertFalse(self.browser.is_authed(), "must NOT be logged in between the two factors")
        opts = self.browser.get("/mfa/verify/begin/").json()
        r = self.browser.post_json("/mfa/verify/complete/", self.device.get(opts, user_handle=self.uh))
        self.assertTrue(r.json()["ok"], r.content)
        self.assertTrue(self.browser.is_authed())

    def test_passkey_sign_in_without_password(self):
        self._enrolled_alice()
        b = Browser()
        b.get("/accounts/login/")
        opts = b.get("/mfa/passkey/begin/").json()
        payload = self.device.get(opts, user_handle=self.uh)
        payload["database"] = "default"
        self.assertTrue(b.post_json("/mfa/passkey/complete/", payload).json()["ok"])
        self.assertTrue(b.is_authed())

    def test_bad_assertions_are_rejected(self):
        self._enrolled_alice()
        for label, kw in (("challenge", {"challenge": b64u(os.urandom(32))}),
                          ("origin", {"origin": "https://evil.example"})):
            b = Browser()
            b.login("alice", PW)
            opts = b.get("/mfa/verify/begin/").json()
            r = b.post_json("/mfa/verify/complete/", self.device.get(opts, **kw))
            self.assertEqual(r.status_code, 400, label)
            self.assertFalse(b.is_authed(), label)

    def test_replayed_or_cloned_authenticator_is_rejected(self):
        self._enrolled_alice()
        b = Browser()
        b.login("alice", PW)
        opts = b.get("/mfa/verify/begin/").json()
        self.assertTrue(b.post_json("/mfa/verify/complete/", self.device.get(opts)).json()["ok"])
        b.logout()
        b2 = Browser()
        b2.login("alice", PW)
        opts2 = b2.get("/mfa/verify/begin/").json()
        self.device.sign_count = 0          # a clone whose counter lags the real one
        r = b2.post_json("/mfa/verify/complete/", self.device.get(opts2))
        self.assertEqual(r.status_code, 400)
        self.assertFalse(b2.is_authed())

    def test_verify_endpoints_refuse_when_no_login_is_in_progress(self):
        b = Browser()
        b.get("/accounts/login/")
        self.assertEqual(b.get("/mfa/verify/").status_code, 302)
        self.assertEqual(b.get("/mfa/verify/begin/").status_code, 400)
        self.assertEqual(b.post_json("/mfa/verify/complete/", {}).status_code, 400)

    def test_registering_the_same_device_twice_is_a_400_not_a_500(self):
        self.browser.login("alice", PW)
        self.assertTrue(self.browser.enroll(self.device).json()["ok"])
        r = self.browser.enroll(self.device, label="again")
        self.assertEqual(r.status_code, 400)
        self.assertIn("already registered", r.json()["error"])
        self.assertEqual(WebAuthnCredential.objects.filter(user=self.alice).count(), 1)

    def test_another_account_cannot_claim_the_same_device(self):
        self.browser.login("alice", PW)
        self.browser.enroll(self.device)
        User.objects.create_user("eve", password=PW, is_staff=True)
        eve = Browser()
        eve.login("eve", PW)
        self.assertEqual(eve.enroll(self.device).status_code, 400)

    def test_address_is_auto_detected_in_debug_but_never_from_the_host_header_otherwise(self):
        User.objects.create_user("carol", password=PW, is_staff=True)
        with override_settings(WEBAUTHN_RP_ID="", WEBAUTHN_ORIGIN="", DEBUG=True):
            b, dev = Browser(), SoftAuthenticator()
            b.login("carol", PW)
            opts = b.get("/mfa/setup/register/begin/?kind=platform", HTTP_HOST="localhost:8765").json()
            payload = dev.create(opts, origin="http://localhost:8765")
            payload["label"] = "x"
            self.assertTrue(b.post_json("/mfa/setup/register/complete/", payload, HTTP_HOST="localhost:8765").json()["ok"])
        User.objects.create_user("dave", password=PW, is_staff=True)
        with override_settings(WEBAUTHN_RP_ID="", WEBAUTHN_ORIGIN="", DEBUG=False):
            b = Browser()
            b.login("dave", PW)
            opts = b.get("/mfa/setup/register/begin/?kind=platform", HTTP_HOST="evil.example").json()
            self.assertEqual(opts["rp"]["id"], "localhost", "must not trust the Host header outside DEBUG")

    def test_policy_banner_for_staff_without_a_device(self):
        self.browser.login("alice", PW)
        self.assertIn(b"Multi-factor authentication is expected", self.browser.get("/dashboard/").content)
        self.browser.enroll(self.device)
        self.assertNotIn(b"Multi-factor authentication is expected", self.browser.get("/dashboard/").content)


@override_settings(WEBAUTHN_RP_ID="localhost", WEBAUTHN_ORIGIN=ORIGIN)
class ArchiveDatabaseTests(TestCase):
    """Regressions for the database switcher: sessions must always live in the default
    database, and the second factor must resolve the user in the CHOSEN database."""
    databases = {"default", "archive"}

    def test_archive_login_mfa_and_session_isolation(self):
        # alice (pk 1) exists in 'default'; bob (also pk 1) exists only in 'archive'.
        alice = User.objects.create_user("alice", password=PW, is_staff=True)
        bob = User.objects.db_manager("archive").create_user("bob_arch", password=PW, is_staff=True)
        self.assertEqual(alice.pk, bob.pk, "this test needs a primary-key collision to mean anything")
        b, dev = Browser(), SoftAuthenticator()

        r = b.login("bob_arch", PW, "archive")
        self.assertEqual(r.status_code, 302, "Archive login used to fail with HTTP 400 (SessionInterrupted)")
        self.assertTrue(b.is_authed())
        self.assertEqual(Session.objects.using("archive").count(), 0, "session rows leaked into archive")

        self.assertTrue(b.enroll(dev).json()["ok"])
        self.assertEqual(WebAuthnCredential.objects.using("archive").filter(user_id=bob.pk).count(), 1)
        self.assertEqual(WebAuthnCredential.objects.using("default").count(), 0)
        b.logout()

        r = b.login("bob_arch", PW, "archive")
        self.assertIn("/mfa/verify/", r["Location"])
        opts = b.get("/mfa/verify/begin/").json()
        self.assertEqual(opts["allowCredentials"][0]["id"], b64u(dev.cred_id), "challenge built for the wrong database")
        self.assertTrue(b.post_json("/mfa/verify/complete/", dev.get(opts)).json()["ok"])
        page = b.get("/dashboard/")
        self.assertIn(b"bob_arch", page.content)
        self.assertNotIn(b"alice", page.content)

        key = b.c.cookies["sessionid"].value
        self.assertTrue(Session.objects.using("default").filter(session_key=key).exists())
        b.logout()
        self.assertFalse(Session.objects.using("default").filter(session_key=key).exists(),
                         "logout must delete the real server-side session")

    def test_passkey_honours_the_database_dropdown(self):
        bob = User.objects.db_manager("archive").create_user("bob_arch", password=PW, is_staff=True)
        dev = SoftAuthenticator()
        b = Browser()
        b.login("bob_arch", PW, "archive")
        b.enroll(dev)
        b.logout()
        uh = str(bob.pk).encode()
        fresh = Browser()
        fresh.get("/accounts/login/")
        payload = dev.get(fresh.get("/mfa/passkey/begin/").json(), user_handle=uh)
        payload["database"] = "default"
        r = fresh.post_json("/mfa/passkey/complete/", payload)
        self.assertEqual(r.status_code, 400)
        self.assertIn("selected database", r.json()["error"])
        payload = dev.get(fresh.get("/mfa/passkey/begin/").json(), user_handle=uh)
        payload["database"] = "archive"
        self.assertTrue(fresh.post_json("/mfa/passkey/complete/", payload).json()["ok"])
