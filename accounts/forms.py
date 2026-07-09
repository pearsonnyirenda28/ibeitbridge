from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from .models import User, Role


class AdminUserCreateForm(UserCreationForm):
    """Used by staff/admins to create new accounts from within the app
    (in addition to Django's /admin/ back-office)."""

    roles = forms.ModelMultipleChoiceField(
        queryset=Role.objects.all(), required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            "username", "first_name", "last_name", "email",
            "department", "roles", "phone_number",
            "is_department_head", "is_council_member", "ward",
            "is_staff", "is_superuser",
        )

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            user.roles.set(self.cleaned_data["roles"])
        return user


class AdminUserEditForm(UserChangeForm):
    """Edit an existing user's profile/role/permission fields. Password is
    changed separately via Django's built-in password-change flow, so it's
    excluded here."""

    password = None
    roles = forms.ModelMultipleChoiceField(
        queryset=Role.objects.all(), required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = User
        fields = (
            "username", "first_name", "last_name", "email",
            "department", "roles", "phone_number",
            "is_department_head", "is_council_member", "ward",
            "is_active", "is_staff", "is_superuser",
        )
