from uuid import uuid4
from collections import Counter

from django import forms
from django.contrib.auth.decorators import login_required
from .intake import owner_intake
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.template.loader import render_to_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from config.accounts.models import EmailIdentity, Role, RoleAssignment, Scope
from config.accounts.throttle import _take_attempt
from config.operations.models import Notice, NotificationEmail, Task
from config.operations.services import preference_enabled
from . import models as m, portal_forms as f
from .access import require
from .invitations import deliver_email, provider_message_id
from .views import people_view
from .registration_report import ACTIONS, registration_counts, registration_rows

FORMS = {"personal": f.PersonalForm, "interests": f.InterestsForm, "idea": f.IdeaForm,
         "skills": f.SkillsForm, "commitment": f.CommitmentForm}
STATUSES = ("Submitted", "Under Review", "More Information Required", "Shortlisted",
            "Invited", "Onboarded", "Waitlisted", "Declined")


@never_cache
def landing(request):
    draft = request.session.get("portal_draft", {})
    return render(request, "portal/landing.html", {
        "showcase": m.CommunityShowcase.objects.filter(published=True)[:8],
        "resume": next((s for s in steps(draft) if s not in draft), "review") if draft else None,
    })


def steps(draft):
    interests = draft.get("interests", {}).get("interests", [])
    return ["personal", "interests", *(["idea"] if "Idea development" in interests else []),
            *(["skills"] if "Skills development" in interests else []), "commitment", "review"]


def answers(section, values):
    rows = []
    for key, field in FORMS[section].base_fields.items():
        value = values.get(key)
        if isinstance(value, bool):
            value = "Yes" if value else "No"
        elif isinstance(value, list):
            value = ", ".join(value)
        if value is None or value == "":
            value = "No separate WhatsApp number provided" if key == "whatsapp" else "Not provided"
        rows.append((field.label, value))
    if section == "commitment":
        rows.extend((f.CommitmentForm.prompts.get(key,key), value) for key,value in values.get("participation", {}).items())
    return rows


def send_event(pk):
    event = m.PortalEvent.objects.select_related("application").get(pk=pk)
    if not event.email_pending:
        return
    try:
        result = deliver_email(event.application.email, "DigiNorth application update",
                      render_to_string("portal/email.html", {"event":event}), event.message,
                      idempotency_key=f"portal-event-{pk}")
    except Exception:
        return  # The pending event can be retried with the same provider key.
    message_id = provider_message_id(result)
    if message_id:
        from config.operations.models import ProviderWebhookEvent
        with transaction.atomic():
            locked = m.PortalEvent.objects.select_for_update().get(pk=pk)
            locked.provider_id = message_id
            locked.email_pending = False
            locked.delivery_status = locked.delivery_status or "accepted"
            locked.save(update_fields=["provider_id", "email_pending", "delivery_status"])
        for event_type in ProviderWebhookEvent.objects.filter(provider_id=message_id).values_list("event_type", flat=True):
            record_delivery(message_id, event_type)


def record_delivery(message_id, event_type):
    states = {"email.delivered": "delivered", "email.bounced": "bounced",
              "email.complained": "complained", "email.failed": "failed"}
    if message_id and event_type in states:
        rows = m.PortalEvent.objects.filter(provider_id=message_id)
        if event_type == "email.delivered":
            rows = rows.exclude(delivery_status__in=("bounced", "complained", "failed"))
        rows.update(delivery_status=states[event_type])


def log(app, actor, note, message=""):
    event = app.events.create(status=app.status, actor=actor, note=note,
                              message=message, email_pending=bool(message))
    if message:
        transaction.on_commit(lambda: send_event(event.pk))


class ReviewSubmission(forms.Form):
    attachment = forms.FileField(label="Idea proposal (PDF, up to 2 MB)")

    def clean_attachment(self):
        file = self.cleaned_data.get("attachment")
        if file:
            if file.size > 2 * 1024 * 1024 or not file.name.lower().endswith(".pdf") or file.read(5) != b"%PDF-":
                raise forms.ValidationError("Choose a PDF of 2 MB or less.")
            file.seek(0)
        return file


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def apply(request, step="personal"):
    row = owner_intake(request.user)
    if not row or row.application_id:
        return redirect("dashboard")
    draft = row.draft
    confirmed = row.confirmed
    institution = draft.get("personal", {}).get("institution", "")
    corrected = f.institution_name(institution)
    if corrected != institution:
        draft["personal"]["institution"] = corrected
    sequence = steps(draft)
    available = next((s for s in sequence if s not in draft or s not in confirmed), "review")
    if request.resolver_match.url_name == "portal-home" and request.method == "GET" and draft:
        return redirect("portal-step", step=available)
    if step not in sequence or sequence.index(step) > sequence.index(available):
        return redirect("portal-step", step=available)
    if step == "review":
        form = ReviewSubmission(request.POST if request.method == "POST" else None, request.FILES)
        if "idea" not in sequence:
            form.fields.pop("attachment")
    elif step == "commitment":
        initial = dict(draft.get(step, {}))
        if isinstance(initial.get("updates"), bool) and step in confirmed:
            initial["updates"] = "yes" if initial["updates"] else "no"
        initial.update({k.lower().replace(" ", "_"): v for k,v in initial.get("participation", {}).items()})
        form = f.CommitmentForm(request.POST if request.method == "POST" else None, initial=initial,
                                interests=draft.get("interests", {}).get("interests", []),
                                level=draft.get("skills", {}).get("level", ""))
    else:
        initial = dict(draft.get(step, {}))
        if step == "personal":
            initial.setdefault("full_name",row.name)
            initial["email"] = row.email
        form = FORMS[step](request.POST if request.method == "POST" else None, initial=initial)
        if step == "personal":
            form.fields["email"].disabled = True
    if request.method == "POST" and form.is_valid():
        if step != "review":
            if step in ("interests", "skills") and draft.get(step) != form.cleaned_data:
                confirmed = [s for s in confirmed if s != "commitment"]
            if step in ("interests","skills") and draft.get(step) != form.cleaned_data and "commitment" in draft:
                # Reconfirm participation when eligibility for follow-up questions changes.
                draft["commitment"].pop("participation", None)
            draft[step] = form.cleaned_data
            sequence = steps(draft)
            row.draft = {k: v for k, v in draft.items() if k in sequence}
            row.confirmed = [s for s in sequence if s in confirmed or s == step]
            row.save(update_fields=["draft","confirmed"])
            next_step = next((key for key in sequence if key not in row.confirmed), "review")
            return redirect("portal-step", step=next_step)
        if not _take_attempt("portal:" + request.META.get("REMOTE_ADDR", ""), 10, timezone.now()):
            return HttpResponse("Too many submissions. Please try again later.", status=429)
        personal = {key: value for key, value in draft["personal"].items() if key in f.PersonalForm.base_fields}
        email = personal.pop("email").strip().lower()
        ref = str(row.reference)
        with transaction.atomic():
            row = m.ApplicantIntake.objects.select_for_update().get(pk=row.pk)
            app, created = m.PortalApplication.objects.get_or_create(email=email, defaults={
                **personal, "reviewer":row.reviewer, "follow_up":row.follow_up, "reference": ref, "interests": draft["interests"]["interests"]})
            if created:
                for section, model in (("idea", m.PortalIdea), ("skills", m.PortalSkills), ("commitment", m.PortalCommitment)):
                    if section in sequence:
                        model.objects.create(application=app, **draft[section])
                if form.cleaned_data.get("attachment"):
                    m.PortalAttachment.objects.create(application=app, data=form.cleaned_data["attachment"].read())
                log(app, None, "Application received.", f"DigiNorth received your application. Your reference is {app.reference}.")
                for manager in reviewers():
                    notice = Notice.objects.create(workspace=manager, event_key=f"portal:{app.pk}", module="people",
                                          kind="application", target=app.pk, title="New public application",
                                          link=reverse("portal-detail", args=[app.pk]))
                    if preference_enabled(manager, "people", "email"):
                        NotificationEmail.objects.create(notice=notice, recipient=manager, dedupe_key=f"portal:{app.pk}:{manager.pk}")
            row.application = app
            row.draft = {}
            row.save(update_fields=["application","draft"])
        request.session["portal_receipt"] = str(app.reference)
        request.session.pop("portal_draft", None)
        request.session.pop("portal_required_steps", None)
        request.session.pop("portal_reference", None)
        return redirect("portal-received")
    labels = {"personal": "Your details", "interests": "Your interests", "idea": "Your idea",
              "skills": "Your skills", "commitment": "Your availability", "review": "Review and submit"}
    return render(request, "portal/apply.html", {"step": step, "form": form, "sequence": sequence,
                  "step_title": labels[step], "navigation": [(s,labels[s],s in confirmed) for s in sequence],
                  "number": sequence.index(step)+1, "back": sequence[sequence.index(step)-1] if step != "personal" else "",
                  "summary": [(s, answers(s, draft[s])) for s in sequence[:-1]] if step == "review" else []})


@never_cache
def receipt(request):
    return render(request, "portal/receipt.html", {"reference": request.session.get("portal_receipt")})


def reviewers():
    return RoleAssignment.objects.filter(role=Role.MANAGEMENT, scope=Scope.ECOSYSTEM, active=True,
        identity__user__is_active=True, identity__development_only=False, people_grants__capability=m.Capability.REVIEW)


def manager(context):
    actor = context["workspace"]
    require(actor, Role.MANAGEMENT, m.Capability.REVIEW)
    if actor.scope != Scope.ECOSYSTEM or actor.identity.development_only:
        raise PermissionDenied
    return actor


class IntakeAssignment(forms.Form):
    intake = forms.IntegerField(min_value=1)
    reviewer = forms.ModelChoiceField(queryset=RoleAssignment.objects.none(), required=False)
    follow_up = forms.DateField(required=False)


@people_view
def queue(request, context):
    actor = manager(context)
    from django.core.paginator import Paginator
    counts = registration_counts()
    stage = request.GET.get("stage", "all")
    if stage == "all" and any(request.GET.get(k) for k in ("skill","interest","location","status","institution")):
        stage = "submitted"
    context.update(heading="Registration report", intro="", total=counts["submitted"],
                   started_total=counts["started"], counts=counts, report_stage=stage, started=stage=="started")
    if stage != "submitted":
        if request.method == "POST":
            assignment = IntakeAssignment(request.POST)
            assignment.fields["reviewer"].queryset = reviewers()
            if not assignment.is_valid():
                return HttpResponse("Invalid follow-up assignment.", status=400)
            updated = m.ApplicantIntake.objects.filter(pk=assignment.cleaned_data["intake"], application=None).update(
                reviewer=assignment.cleaned_data["reviewer"], follow_up=assignment.cleaned_data["follow_up"])
            if not updated:
                return HttpResponse("Registration changed. Refresh the report.", status=409)
            return redirect(request.get_full_path())
        rows = registration_rows(stage == "started")
        query = request.GET.get("q","").strip().casefold()
        if query:
            rows = [r for r in rows if any(query in str(r[k]).casefold() for k in ("name","email","phone","institution","stage"))]
        if request.GET.get("export"):
            import csv
            require(actor, Role.MANAGEMENT, m.Capability.EXPORT)
            response = HttpResponse(content_type="text/csv", headers={"Content-Disposition": 'attachment; filename="registrations.csv"'})
            writer = csv.writer(response)
            writer.writerow(["Reference","Name","Email","Phone","Institution","Stage","Follow-up owner","Follow-up date","Next action"])
            for r in rows:
                values = [r[k] for k in ("reference","name","email","phone","institution","stage")]
                values.extend([r["reviewer"].identity.email if r["reviewer"] else "Unassigned",r["follow_up"] or "",r["action"]])
                writer.writerow(["'" + str(v) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v for v in values])
            return response
        return render(request,"portal/all_registrations.html", {**context,"rows":Paginator(rows,30).get_page(request.GET.get("page")),
            "reviewers":reviewers().select_related("identity"), "query":request.GET.get("q",""),
            "can_export":actor.people_grants.filter(capability=m.Capability.EXPORT).exists()})
    records = m.PortalApplication.objects.all()
    stats = records.values("status").annotate(total=Count("pk")).order_by("status")
    charts = {name: Counter() for name in ("Applications by month", "Interest distribution", "Skill distribution", "Location distribution", "Pathways")}
    for date, interests, topics, city in records.values_list("submitted", "interests", "skills__topics", "city").iterator():
        charts["Applications by month"][date.strftime("%Y-%m")] += 1
        charts["Interest distribution"].update(interests)
        charts["Skill distribution"].update(topics or [])
        charts["Location distribution"][city or "Unspecified"] += 1
        pathways = [key for key in ("Idea development","Skills development") if key in interests]
        charts["Pathways"][" and ".join(pathways) or "Other interests"] += 1
    for key, lookup in (("status","status"), ("location","city__icontains"), ("institution","institution__icontains"),
                        ("interest","interests__icontains"), ("skill","skills__topics__icontains")):
        if request.GET.get(key):
            records = records.filter(**{lookup:request.GET[key][:150]})
    q = request.GET.get("q", "")[:150]
    records = records.filter(Q(full_name__icontains=q)|Q(email__icontains=q)|Q(phone__icontains=q)).order_by("-submitted")
    if request.GET.get("export"):
        import csv
        require(actor, Role.MANAGEMENT, m.Capability.EXPORT)
        response = HttpResponse(content_type="text/csv", headers={"Content-Disposition": 'attachment; filename="applications.csv"'})
        writer = csv.writer(response)
        writer.writerow(["Reference","Name","Email","Phone","Institution","Stage","Follow-up owner","Follow-up date","Next action"])
        for app in records.select_related("reviewer__identity").iterator():
            row = [app.reference, app.full_name, app.email, app.phone, app.institution, app.status,
                   app.reviewer.identity.email if app.reviewer else "Unassigned", app.follow_up or "",
                   ACTIONS.get(app.status, "Open the application")]
            writer.writerow(["'" + str(v) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v for v in row])
        return response
    return render(request,"portal/queue.html",{**context,"stats":stats,"records":Paginator(records,30).get_page(request.GET.get("page")),
                  "charts":[(name, data.most_common(12), max(data.values(), default=1)) for name,data in charts.items()],
                  "statuses":STATUSES,"filters":request.GET,"can_export":actor.people_grants.filter(capability=m.Capability.EXPORT).exists()})


class Decision(forms.Form):
    status = forms.ChoiceField(choices=[(v,v) for v in STATUSES])
    reviewer = forms.ModelChoiceField(queryset=RoleAssignment.objects.none(), required=False)
    follow_up = forms.DateField(required=False, widget=forms.DateInput(attrs={"type":"date"}))
    note = forms.CharField(max_length=2000, label="Internal review or follow-up note", widget=forms.Textarea)
    message = forms.CharField(required=False, max_length=1500, label="Optional message to applicant", widget=forms.Textarea)


def review_fields(app):
    fields = {}
    if "Idea development" in app.interests:
        fields.update(problem_clarity="Problem clarity and impact", feasibility="Feasibility, technical complexity and resources",
                      collaborators="Potential collaborators")
    if "Skills development" in app.interests:
        fields.update(knowledge="Current knowledge and learning objectives", suitability="Availability and practical project suitability",
                      potential="Potential contribution")
    return fields


def link_member(app, member):
    profile, _ = m.Profile.objects.select_for_update().get_or_create(identity=member.identity)
    for field, value in (("phone",app.phone),("location",app.city),("institution",app.institution),
                         ("interests",", ".join(app.interests)),("skills",", ".join(app.skills.topics) if hasattr(app,"skills") else "")):
        previous = getattr(profile, field)
        if field in ("interests", "skills") and previous:
            values = [item.strip() for item in (previous + ", " + value).split(",") if item.strip()]
            value = ", ".join(dict.fromkeys(values))
        elif previous:
            continue
        setattr(profile, field, value[:profile._meta.get_field(field).max_length])
    profile.save()
    app.member, app.onboarded, app.status = member, timezone.now(), "Onboarded"
    app.save()


def accepted_invitation(invitation, member):
    app = m.PortalApplication.objects.select_for_update().filter(invitation=invitation, member=None).first()
    if app and member and app.status == "Invited" and member.identity.email.lower() == app.email.lower():
        link_member(app, member)
        log(app, invitation.invited_by, "Member activated by invitation.", "Welcome to the DigiNorth community.")


@people_view
@require_http_methods(["GET", "POST"])
def detail(request, context, pk):
    actor = manager(context)
    app = get_object_or_404(m.PortalApplication, pk=pk)
    form = Decision(request.POST if request.method=="POST" else None, initial={
        "status":app.status,"reviewer":app.reviewer_id,"follow_up":app.follow_up})
    form.fields["reviewer"].queryset = reviewers()
    criteria = review_fields(app)
    for key, label in criteria.items():
        form.fields[key] = forms.CharField(label=label, required=False, max_length=600, widget=forms.Textarea(attrs={"rows":2}))
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            app = m.PortalApplication.objects.select_for_update().get(pk=pk)
            previous = app.status
            target = data["status"]
            member = m.Membership.objects.filter(identity__email__iexact=app.email,scope=Scope.ECOSYSTEM,
                                                  identity__development_only=False).first()
            verified = m.ApplicantIntake.objects.filter(application=app,identity__email__iexact=app.email,
                identity__development_only=False,identity__user__is_active=True).select_related("identity").first()
            if app.invitation_id and previous == "Invited" and target not in ("Invited", "Onboarded") and app.invitation.status in ("outstanding", "draft"):
                form.add_error("status", "Revoke the active invitation before changing this decision.")
            elif app.member_id and target != "Onboarded":
                form.add_error("status","This application is already linked to a member.")
            elif target in ("Invited","Onboarded") and previous not in ("Shortlisted","Invited","Onboarded"):
                form.add_error("status","Shortlist the application before onboarding.")
            elif target == "Onboarded" and not member and not verified:
                form.add_error("status","Invite the applicant to activate their membership first.")
            elif target == "Invited" and not app.invitation_id and not member and not verified:
                require(actor, Role.MANAGEMENT, m.Capability.INVITE)
                phones = m.Profile.objects.exclude(phone="").values_list("phone", flat=True).iterator()
                if EmailIdentity.objects.filter(email__iexact=app.email).exists() or any(
                    "".join(c for c in phone if c.isdigit()) == app.phone for phone in phones
                ):
                    form.add_error("status","Possible existing account. Reconcile the member identity before inviting.")
                else:
                    first, _, last = app.full_name.partition(" ")
                    app.invitation, _ = m.Invitation.objects.get_or_create(scope=Scope.ECOSYSTEM,email=app.email,
                        status__in=["draft","outstanding"],defaults={"first_name":first,"last_name":last,"phone":app.phone,
                        "invited_by":actor,"role":Role.MEMBER,"status":"draft"})
                    if app.invitation.role != Role.MEMBER or app.invitation.invited_by.identity.development_only:
                        form.add_error("status","An incompatible invitation already exists.")
            if not form.errors:
                if target=="Onboarded" and not app.member_id:
                    require(actor, Role.MANAGEMENT, m.Capability.MEMBERS)
                    if not member:
                        assignment, _ = RoleAssignment.objects.get_or_create(identity=verified.identity,
                            scope=Scope.ECOSYSTEM, role=Role.MEMBER)
                        if not assignment.active:
                            raise PermissionDenied
                        member = m.Membership.objects.get(identity=verified.identity,scope=Scope.ECOSYSTEM)
                    link_member(app,member)
                app.status, app.reviewer, app.follow_up = target, data["reviewer"], data["follow_up"]
                app.save()
                message = data["message"] or (f"Your DigiNorth application {app.reference} is now {target}." if previous!=target else "")
                notes = [data["note"], f"Reviewer: {app.reviewer or 'Unassigned'}", f"Follow-up: {app.follow_up or 'Unscheduled'}"]
                notes.extend(f"{label}: {data[key]}" for key,label in criteria.items() if data[key])
                log(app,actor,"\n".join(notes),message)
                return redirect("portal-detail",pk=pk)
    personal_answers = answers("personal", app.__dict__)
    for label, value in (("Country of residence", app.country), ("State of residence", app.state), ("City", app.city)):
        if value:
            personal_answers.append((label, value))
    sections = [("Personal", personal_answers)]
    for section in ("idea","skills","commitment"):
        if hasattr(app,section):
            sections.append((section.title(),answers(section,getattr(app,section).__dict__)))
    return render(request,"portal/detail.html",{**context,"app":app,"sections":sections,"form":form,
                  "work":project_work(app.member, actor) if app.member_id else None})


def project_work(member, actor):
    from config.operations.policies import records
    tasks = records(actor, "task").filter(assignee__identity=member.identity, project__isnull=False).exclude(
        status=Task.Status.DRAFT).select_related("project").prefetch_related("submissions__files")
    completed = tasks.filter(status=Task.Status.APPROVED, completed__isnull=False,
        submissions__author__identity=member.identity, submissions__reviews__status=Task.Status.APPROVED).distinct()
    return {"tasks": tasks, "completed": completed.count(), "assigned": tasks.count()}


@people_view
def attachment(request, context, pk):
    manager(context)
    item = get_object_or_404(m.PortalAttachment, application_id=pk)
    return HttpResponse(bytes(item.data), content_type="application/octet-stream",
                        headers={"Content-Disposition":'attachment; filename="idea-proposal.pdf"'})
