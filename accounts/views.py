from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.views import LoginView
from django.contrib import messages
from django.conf import settings
from django.db.models import Count
from django.shortcuts import render, redirect, get_object_or_404
from .models import User
from .forms import AdminUserCreateForm, AdminUserEditForm, DatabaseAuthenticationForm


class BrandedLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = DatabaseAuthenticationForm

    def post(self, request, *args, **kwargs):
        from core.db_router import set_current_db_alias
        valid_aliases = {alias for alias, _ in settings.DATABASE_CHOICES}
        chosen = request.POST.get("database", "default")
        set_current_db_alias(chosen if chosen in valid_aliases else "default")
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.get_user()
        chosen_db = form.cleaned_data.get("database", "default")

        # SECOND FACTOR CHECK. If this account has registered a biometric
        # / security-key device, the username+password just verified is
        # only the FIRST factor -- do NOT call Django's login() yet.
        # Instead, remember who is mid-login in the session (the only
        # way the /mfa/verify/ views know who to challenge) and send them
        # to the second-factor page. Real login() happens in
        # mfa.views.mfa_authenticate_complete, only after the device
        # signature checks out.
        #
        # Any stale half-finished MFA state from a previous abandoned
        # attempt is cleared first so it can't leak into this one.
        from mfa.utils import user_has_mfa
        if user_has_mfa(user, self.request):
            for key in ("mfa_pending_user_id", "mfa_pending_db_alias", "mfa_auth_challenge"):
                self.request.session.pop(key, None)
            self.request.session["mfa_pending_user_id"] = user.pk
            self.request.session["mfa_pending_db_alias"] = chosen_db
            return redirect("mfa:verify")

        response = super().form_valid(form)
        # No second factor required for this account -- login succeeded
        # outright. Remember the database choice for every subsequent
        # request this session makes (read by
        # core.middleware.DatabaseSwitchMiddleware).
        self.request.session["db_alias"] = chosen_db
        return response


def _is_admin(user):
    return user.is_authenticated and user.is_superuser


@login_required
@user_passes_test(_is_admin)
def user_list(request):
    users = (
        User.objects.select_related("department").prefetch_related("roles")
        .annotate(mfa_count=Count("webauthn_credentials"))  # one query, not one per row
        .order_by("username")
    )
    return render(request, "accounts/user_list.html", {"users": users})


@login_required
@user_passes_test(_is_admin)
def user_create(request):
    if request.method == "POST":
        form = AdminUserCreateForm(request.POST)
        if form.is_valid():
            user = form.save()
            from django.conf import settings
            from notifications.services import notify
            notify(
                user, category="system", title=f"Welcome to {settings.BRAND_SHORT_NAME}",
                message="Your account has been created. Explore the dashboard to get started.",
                link="/dashboard/",
            )
            messages.success(request, f"User '{user.username}' created.")
            return redirect("accounts:user_list")
    else:
        form = AdminUserCreateForm()
    return render(request, "accounts/user_form.html", {"form": form, "mode": "create"})


@login_required
@user_passes_test(_is_admin)
def user_edit(request, pk):
    target_user = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        form = AdminUserEditForm(request.POST, instance=target_user)
        if form.is_valid():
            form.save()
            messages.success(request, f"User '{target_user.username}' updated.")
            return redirect("accounts:user_list")
    else:
        form = AdminUserEditForm(instance=target_user)
    return render(request, "accounts/user_form.html", {"form": form, "mode": "edit", "target_user": target_user})


@login_required
@user_passes_test(_is_admin)
def user_delete(request, pk):
    target_user = get_object_or_404(User, pk=pk)
    if target_user == request.user:
        messages.error(request, "You can't delete your own account while logged in as it.")
        return redirect("accounts:user_list")
    if request.method == "POST":
        username = target_user.username
        target_user.delete()
        messages.success(request, f"User '{username}' deleted.")
        return redirect("accounts:user_list")
    return render(request, "accounts/user_confirm_delete.html", {"target_user": target_user})

