from django.urls import path
from . import views

app_name = "workflows"

urlpatterns = [
    path("", views.workflow_list, name="list"),
    path("start/", views.workflow_start, name="start"),
    path("<uuid:pk>/", views.workflow_detail, name="detail"),
    path("<uuid:pk>/action/", views.workflow_action, name="action"),
]
