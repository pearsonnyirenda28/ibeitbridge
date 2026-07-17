from django.contrib import admin
from .models import OCRResult


@admin.register(OCRResult)
class OCRResultAdmin(admin.ModelAdmin):
    list_display = ("document", "engine_used", "confidence_score", "processed_at")
    search_fields = ("extracted_text", "summary", "document__title")
    readonly_fields = ("processed_at",)
