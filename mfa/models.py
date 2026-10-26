from django.db import models
from django.conf import settings


class WebAuthnCredential(models.Model):
    """A registered authenticator: the device's built-in biometric (Face ID,
    Touch ID, Windows Hello, Android fingerprint) or a hardware security key.

    Only a PUBLIC KEY and a signature counter are stored. No face, no
    fingerprint, no biometric template ever reaches this server -- the device
    does the matching locally and just returns a signed "verified".

    WebAuthn only works over `localhost` or genuine HTTPS (a browser rule).
    See WEBAUTHN_RP_ID / WEBAUTHN_ORIGIN in settings.py.
    """

    KIND_CHOICES = [
        ("platform", "Built-in biometric (Face / Fingerprint / PIN)"),
        ("security_key", "Security key (USB / NFC)"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="webauthn_credentials"
    )
    credential_id = models.BinaryField(unique=True)
    public_key = models.BinaryField()
    sign_count = models.PositiveIntegerField(default=0)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default="platform")
    label = models.CharField(
        max_length=100, blank=True,
        help_text="e.g. 'MacBook Face ID', 'Windows Hello', 'YubiKey'",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.label or f"Security device ({self.created_at:%Y-%m-%d})"
