from django.urls import path
from . import views

app_name = "board_meetings"

urlpatterns = [
    path("", views.meeting_list, name="list"),
    path("new/", views.meeting_create, name="create"),
    path("<uuid:pk>/", views.meeting_detail, name="detail"),
    path("<uuid:pk>/status/<str:status>/", views.meeting_set_status, name="set_status"),
    path("<uuid:pk>/join/", views.meeting_join, name="join"),
    path("<uuid:pk>/calendar.ics", views.meeting_ics, name="ics"),
    path("<uuid:pk>/run/", views.meeting_run, name="run"),
    path("<uuid:pk>/run/attendance/<int:user_id>/", views.meeting_toggle_attendance, name="toggle_attendance"),
    path("<uuid:pk>/run/agenda/<int:item_id>/<str:status>/", views.meeting_set_agenda_status, name="set_agenda_status"),
    path("<uuid:pk>/run/notes/", views.meeting_save_notes, name="save_notes"),
    path("<uuid:pk>/minutes/", views.meeting_minutes_edit, name="minutes_edit"),
    path("<uuid:pk>/minutes/export/", views.meeting_minutes_export, name="minutes_export"),
    path("resolutions/", views.resolution_list, name="resolution_list"),
    path("resolutions/new/", views.resolution_create, name="resolution_create"),
    path("resolutions/<uuid:pk>/", views.resolution_detail, name="resolution_detail"),
    path("resolutions/<uuid:pk>/history/", views.resolution_history, name="resolution_history"),
    path("resolutions/<uuid:pk>/pdf/", views.resolution_pdf, name="resolution_pdf"),
]
