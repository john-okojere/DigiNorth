from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import PasswordChangeView
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods, require_POST

from .access import WORKSPACE_SESSION_KEY, authorised_workspaces
from .forms import SignInForm
from .throttle import WINDOW, allow_login_attempt

INVALID_CREDENTIALS = "The email address or password is incorrect."


class DigiNorthPasswordChangeView(LoginRequiredMixin, PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("operations:account")

    def form_valid(self, form):
        messages.success(self.request, "Password changed.")
        return super().form_valid(form)


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def sign_in(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = SignInForm(request.POST if request.method == "POST" else None, label_suffix="")
    status = 200
    if request.method == "POST":
        valid = form.is_valid()
        email = form.cleaned_data.get("email")
        if not allow_login_attempt(request, email):
            form.add_error(None, "Too many sign-in attempts. Try again in a few minutes.")
            status = 429
        elif valid:
            user = authenticate(request, email=email, password=form.cleaned_data["password"])
            if user is not None:
                login(request, user)
                request.session.set_expiry(14 * 24 * 60 * 60 if form.cleaned_data["remember"] else 0)
                return redirect("dashboard")
            form.add_error(None, INVALID_CREDENTIALS)

    response = render(request, "accounts/login.html", {"form": form}, status=status)
    if status == 429:
        response.headers["Retry-After"] = str(int(WINDOW.total_seconds()))
    return response


@never_cache
@require_POST
@csrf_protect
def sign_out(request):
    logout(request)
    return redirect("login")


@never_cache
@login_required
@require_POST
@csrf_protect
def switch_workspace(request):
    workspace = request.POST.get("workspace", "")
    if not (workspace.isascii() and workspace.isdecimal() and len(workspace) <= 18):
        return HttpResponseForbidden("Workspace unavailable.")
    assignment = authorised_workspaces(request.user).filter(pk=int(workspace)).first()
    if assignment is None:
        return HttpResponseForbidden("Workspace unavailable.")
    request.session[WORKSPACE_SESSION_KEY] = assignment.pk
    destination = request.POST.get("destination")
    if destination == "community-applications":
        return redirect("portal-queue")
    if destination == "people":
        return redirect("people:index")
    from config.operations.policies import MODULES
    if destination in MODULES:
        return redirect("operations:index", module=destination)
    return redirect("dashboard")

