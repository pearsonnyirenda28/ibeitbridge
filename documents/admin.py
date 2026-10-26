from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin
from .models import Document, DocumentCategory


@admin.register(DocumentCategory)
class DocumentCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent")


@admin.register(Document)
class DocumentAdmin(SimpleHistoryAdmin):
    list_display = ("title", "department", "category", "ocr_status", "is_confidential", "version", "created_at")
    list_filter = ("department", "category", "ocr_status", "is_confidential")
    search_fields = ("title", "description")

    def has_view_permission(self, request, obj=None):
        return request.user.is_staff

    def has_change_permission(self, request, obj=None):
        # Anyone with admin access can view a document's record, but only
        # superusers can actually edit it here. Regular uploads/edits for
        # non-superusers should go through the in-app upload flow instead.
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser
