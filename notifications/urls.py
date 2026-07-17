from django.urls import path
from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.notification_list, name="list"),
    path("<int:pk>/read/", views.notification_mark_read, name="mark_read"),
    path("mark-all-read/", views.notification_mark_all_read, name="mark_all_read"),
    path("unread.json", views.notifications_unread_json, name="unread_json"),
    path("<int:pk>/read.json", views.notification_mark_read_json, name="mark_read_json"),
]
