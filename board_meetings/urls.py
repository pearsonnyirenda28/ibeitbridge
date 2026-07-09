from django.urls import path
from . import views

app_name = "board_meetings"

urlpatterns = [
    path("", views.meeting_list, name="list"),
    path("new/", views.meeting_create, name="create"),
    path("resolutions/<uuid:pk>/", views.resolution_detail, name="resolution_detail"),
]
