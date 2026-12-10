from datetime import timedelta
from uuid import uuid4

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from config.accounts.models import EmailIdentity
from config.accounts.throttle import _take_attempt
from .forms import ActivationForm
from .invitations import deliver_email, provider_message_id
from .models import ApplicantIntake, PortalApplication
from .portal_forms import PersonalForm


class StartForm(PersonalForm):
    consent = forms.BooleanField(label="I agree to DigiNorth using these details to set up my application and contact me about it.")


def owner_intake(user):
    identity = getattr(user, "email_identity", None)
    if identity and not identity.development_only:
        row = ApplicantIntake.objects.filter(email__iexact=identity.email).first()
        if row and row.identity_id is None:
            ApplicantIntake.objects.filter(pk=row.pk,identity=None).update(identity=identity)
            row.refresh_from_db()
        if row and row.identity_id == identity.pk:
            return row


def queue_intake(email, name, application=None, renew=False, personal=None):
    with transaction.atomic():
        defaults = {"name":name, "application":application}
        if personal and not application:
            defaults.update(draft={"personal":personal}, confirmed=["personal"])
        row, created = ApplicantIntake.objects.select_for_update().get_or_create(
            email=email.lower(), defaults=defaults)
        if application and not row.application_id:
            row.application = application
            row.save(update_fields=["application"])
        if not created and renew and row.requested < timezone.now() - timedelta(minutes=15):
            row.invite_version += 1
            row.requested = timezone.now()
            row.provider_id = ""
            row.save(update_fields=["invite_version","requested","provider_id"])
        if created or renew and not row.provider_id:
            transaction.on_commit(lambda: send_invite(row.pk))
    return row


def invitation_html(body, action, url):
    origin = settings.PUBLIC_BASE_URL.rstrip("/")
    return render_to_string("portal/invitation_email.html", {
        "body": body, "action": action, "url": url,
        "logo_url": origin + static("images/diginorth-email-logo.png"),
        "photo_url": origin + static("images/community-invitation.jpg"),
    })


def send_invite(pk):
    row = ApplicantIntake.objects.get(pk=pk)
    if row.provider_id:
        return
    existing = EmailIdentity.objects.filter(email__iexact=row.email).exists()
    # Stable across retries. Only the email recipient gets the signed credential.
    token = signing.Signer(salt="applicant-activation").sign_object([str(row.reference),row.invite_version])
    path = reverse("login") if existing else reverse("intake-activate",args=[token])
    url = settings.PUBLIC_BASE_URL.rstrip("/") + path
    action = "Sign in to your dashboard" if existing else "Create your account"
    body = "Your submitted application is saved." if row.application_id else "Your details are saved. Open your dashboard to complete your onboarding checklist at your own pace."
    try:
        result = deliver_email(row.email,"Your DigiNorth application dashboard",
            invitation_html(body, action, url),
            f"{body}\n\n{action}: {url}",idempotency_key=f"applicant-{row.reference}-{row.invite_version}")
        message_id = provider_message_id(result)
        if not message_id:
            raise ValueError("No provider receipt")
    except Exception as error:
        ApplicantIntake.objects.filter(pk=pk,invite_version=row.invite_version).update(mail_error=type(error).__name__)
        return
    ApplicantIntake.objects.filter(pk=pk,invite_version=row.invite_version).update(provider_id=message_id,mail_error="")


@never_cache
@require_http_methods(["GET","POST"])
def start(request):
    if request.user.is_authenticated and owner_intake(request.user):
        return redirect("intake-checklist")
    form = StartForm(request.POST if request.method=="POST" else None)
    if request.method=="POST" and form.is_valid():
        email = form.cleaned_data["email"].lower()
        if not _take_attempt("intake:"+request.META.get("REMOTE_ADDR",""),10,timezone.now()):
            return HttpResponse("Please try again later.",status=429)
        app = PortalApplication.objects.filter(email__iexact=email).first()
        personal = {key:form.cleaned_data[key] for key in PersonalForm.base_fields}
        personal["email"] = email
        queue_intake(email,personal["full_name"],app,renew=True,personal=personal)
        return redirect("intake-sent")
    return render(request,"portal/apply.html",{"form":form,"step":"personal","step_title":"Your details","public_start":True})


@never_cache
@require_http_methods(["GET","POST"])
def activate(request, token):
    try:
        ref, version = signing.Signer(salt="applicant-activation").unsign_object(token)
    except (signing.BadSignature, ValueError, TypeError):
        return HttpResponse("Invalid account link.",status=400)
    with transaction.atomic():
        row = get_object_or_404(ApplicantIntake.objects.select_for_update(),reference=ref,invite_version=version)
        if row.identity_id or EmailIdentity.objects.filter(email__iexact=row.email).exists():
            return redirect("login")
        if row.requested < timezone.now()-timedelta(days=7):
            return redirect("portal-home")
        first, _, last = row.name.partition(" ")
        user = get_user_model()(username=uuid4().hex,email=row.email,first_name=first,last_name=last)
        form = ActivationForm(request.POST if request.method=="POST" else None,user=user)
        if request.method=="POST" and form.is_valid():
            try:
                with transaction.atomic():
                    user.set_password(form.cleaned_data["password1"])
                    user.save()
                    row.identity = EmailIdentity.objects.create(user=user,email=row.email)
                    row.save(update_fields=["identity"])
            except IntegrityError:
                return redirect("login")
            login(request,user,backend="config.accounts.backends.EmailBackend")
            return redirect("dashboard")
    response = render(request,"portal/account.html",{"heading":"Create your DigiNorth account",
        "form":form,"intro":"Choose a password to access your onboarding checklist.","button":"Create account"})
    response["Referrer-Policy"] = "same-origin"
    return response


@never_cache
@login_required
def checklist(request):
    from .portal import steps
    row = owner_intake(request.user)
    if not row:
        return redirect("dashboard")
    app = row.application
    draft = {"interests":{"interests":app.interests}} if app else row.draft
    names = {"personal":"Contact and background","interests":"Interests and pathways","skills":"Skills and learning goals",
             "idea":"Your project idea","commitment":"Availability and participation","review":"Review and submit"}
    sequence = steps(draft)
    available = next((s for s in sequence if s not in row.confirmed),"review")
    items = [(names[s], bool(app or s in row.confirmed), reverse("portal-step",args=[s])
              if not app and sequence.index(s)<=sequence.index(available) else "") for s in sequence]
    return render(request,"portal/checklist.html",{"items":items,"app":app,"name":row.name,
        "continue_url": reverse("portal-step", args=[available]) if not app else "",
        "continue_label": names[available], "completed":sum(done for _,done,_ in items),"total":len(items)})
