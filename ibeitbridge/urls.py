from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("departments/", include("departments.urls")),
    path("documents/", include("documents.urls")),
    path("workflows/", include("workflows.urls")),
    path("board-meetings/", include("board_meetings.urls")),
    path("notifications/", include("notifications.urls")),
    path("mfa/", include("mfa.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

admin.site.site_header = "iBeitbridge Administration"
admin.site.site_title = "iBeitbridge"
admin.site.index_title = "Beitbridge Municipality — System Administration"
