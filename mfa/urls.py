from django.urls import path
from . import views

app_name = "mfa"

urlpatterns = [
    path("setup/", views.mfa_setup, name="setup"),
    path("setup/register/begin/", views.mfa_register_begin, name="register_begin"),
    path("setup/register/complete/", views.mfa_register_complete, name="register_complete"),
    path("setup/<int:pk>/remove/", views.mfa_remove_credential, name="remove_credential"),
    path("verify/", views.mfa_verify, name="verify"),
    path("verify/begin/", views.mfa_authenticate_begin, name="authenticate_begin"),
    path("verify/complete/", views.mfa_authenticate_complete, name="authenticate_complete"),
    path("passkey/begin/", views.passkey_begin, name="passkey_begin"),
    path("passkey/complete/", views.passkey_complete, name="passkey_complete"),
]
