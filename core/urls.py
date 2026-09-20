from django.urls import path
from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("system-overview/", views.system_overview, name="system_overview"),
    path("admin-console/", views.admin_console, name="admin_console"),
    path("admin-console/about/", views.about_system, name="about_system"),
    path("admin-console/how-to-use/", views.how_to_use, name="how_to_use"),
    path("admin-console/<slug:model_slug>/", views.admin_model_list, name="admin_model_list"),
    path("admin-console/<slug:model_slug>/new/", views.admin_model_create, name="admin_model_create"),
    path("admin-console/<slug:model_slug>/<str:pk>/edit/", views.admin_model_edit, name="admin_model_edit"),
    path("admin-console/<slug:model_slug>/<str:pk>/delete/", views.admin_model_delete, name="admin_model_delete"),
    path("manifest.json", views.web_manifest, name="web_manifest"),
    path("sw.js", views.service_worker, name="service_worker"),
    path("offline/", views.offline_page, name="offline"),
    path("predict-text/", views.predict_text, name="predict_text"),
    path("session-ping/", views.session_ping, name="session_ping"),
]
