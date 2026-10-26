from django.contrib import admin
from .models import WebAuthnCredential


@admin.register(WebAuthnCredential)
class WebAuthnCredentialAdmin(admin.ModelAdmin):
    list_display = ("user", "label", "kind", "sign_count", "created_at", "last_used_at")
    list_filter = ("kind",)
    search_fields = ("user__username", "label")
    readonly_fields = ("credential_id", "public_key", "sign_count")
