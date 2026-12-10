import csv
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef, Prefetch
from django.http import HttpResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from config.accounts.access import WORKSPACE_TIME_ZONE, available_roles
from config.accounts.models import Role
from config.dashboard.layout import workspace_context
from config.operations import models as operations
from config.operations.policies import records as operational_records

from . import models as m, selectors as s, services as service
from .access import active_support, assignments, eligible_ambassadors, memberships, require, visible_members
from .onboarding import STATUSES, filter_status


def people_view(view):
    @never_cache
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        context = workspace_context(request)
        if context is None:
            return render(request, "accounts/no_workspace.html", status=403)
        context.update(active_nav="People", people_page=True,
                       people_demo=context["workspace"].identity.development_only)
        with timezone.override(WORKSPACE_TIME_ZONE):
            return view(request, context, *args, **kwargs)
    return wrapped


def tab_url(tab):
    return reverse("people:index", query={"tab": tab})


def link(label, action, pk=None):
    return (label, reverse("people:action", args=[action, pk or 0]))


def label(record):
    return record.user.get_full_name() or record.email


def profile_for(workspace):
    return m.Profile.objects.filter(identity=workspace.identity).defer("photo").first() or m.Profile(identity=workspace.identity)


def annotated_members(records, scope):
    return records.annotate(has_photo=Exists(m.Profile.objects.filter(
        identity_id=OuterRef("identity_id"), photo__isnull=False,
    ))).prefetch_related(Prefetch("identity__assignments", queryset=available_roles().filter(
        scope=scope,
    ), to_attr="scoped_roles"))


@people_view
@require_safe
def index(request, context):
    workspace = context["workspace"]
    if workspace.role == Role.MEMBER:
        profile = profile_for(workspace)
        member = memberships(workspace).filter(identity=workspace.identity).first()
        personal = [
            ("Full name", context["name"], True), ("Email address", workspace.identity.email, True),
            ("Phone number", profile.phone, True), ("Location", profile.location, True),
            ("Institution", profile.institution, False), ("Department", profile.department, False),
            ("Academic level", profile.academic_level, False), ("Education", profile.education, True),
            ("Occupation", profile.occupation, True), ("Biography", profile.biography, True),
            ("Skills", profile.skills, True), ("Interests", profile.interests, True),
            ("Operational area", workspace.get_scope_display(), True),
            ("Registered", member.joined if member else None, True),
            ("Activated", member.activated_at if member else None, True),
            ("Profile updated", profile.updated, True),
            ("Account status", "Active" if request.user.is_active else "Inactive", True),
            ("Membership status", member.get_status_display() if member else None, True),
        ]
        return render(request, "people/member.html", {
            **context, "heading": "People",
            "intro": "View and manage your personal information, profile and onboarding progress.",
            "profile": profile, "member": member,
            "onboarding": service.onboarding(member, profile, workspace.scope, actor=workspace),
            "personal": [(key, value) for key, value, always in personal if value or always],
            "member_support": active_support().filter(member=member, ambassador__scope=workspace.scope) if member else (),
            "member_applications": m.Application.objects.filter(applicant=workspace.identity, program__scope=workspace.scope)
            .exclude(status=m.ApplicationStatus.DRAFT).select_related("program").order_by("-submitted", "-pk"),
            "own_appointments": m.Appointment.objects.filter(
                assignment__identity=workspace.identity, assignment__scope=workspace.scope,
            ).select_related("assignment").order_by("-appointed"),
        })
    return directory(request, context)


def directory(request, context):
    workspace = context["workspace"]
    management = workspace.role == Role.MANAGEMENT
    if management:
        members, appointments, apps, grants = s.management_records(workspace)
        records = {"members": members, "appointments": appointments}
        if m.Capability.REVIEW in grants:
            records["applications"] = apps
        pending = apps.filter(status__in=[m.ApplicationStatus.SUBMITTED, m.ApplicationStatus.REVIEW,
                                          m.ApplicationStatus.CLARIFY, m.ApplicationStatus.WAITLISTED]).count()
        roles = available_roles().filter(scope=workspace.scope, identity__development_only=False)
        if workspace.identity.development_only:
            roles = roles.filter(identity__in=members.values("identity_id"))
        metrics = [
            ("Total members", members.count(), "Unique within scope", "users", "blue", "members"),
            ("Academy students", members.filter(enrolled=True, program__academy=True, program__scope=workspace.scope).count(),
             "Recorded enrollments", "graduation-cap", "blue", "members"),
            ("Ambassadors", roles.filter(role=Role.AMBASSADOR).count(),
             "Active scoped roles", "users-round", "blue", None),
            ("Management", roles.filter(role=Role.MANAGEMENT).count(),
             "Active scoped roles", "shield-check", "blue", None),
            ("Applications", apps.count() if m.Capability.REVIEW in grants else "—",
             f"{pending} pending or under review" if m.Capability.REVIEW in grants else "Review access required",
             "clipboard-list", "blue", "applications" if m.Capability.REVIEW in grants else None),
            ("Appointments", appointments.count(), f"{appointments.filter(assignment__in=roles).count()} active",
             "calendar-days", "blue", "appointments"),
        ]
        recent = [(label(item.assignment.identity), item.responsibility, item.appointed, "user-round")
                  for item in appointments.order_by("-appointed")[:3]]
        chart = s.distribution(apps, ((value, title) for value, title in m.ApplicationStatus.choices
                                     if value != m.ApplicationStatus.DRAFT), s.APPLICATION_COLORS)
        side_title, side_tab, chart_title = "Recent appointments", "appointments", "Application status"
        heading = "People — Members, Appointments, Applications"
        intro = "Oversee member records, role appointments and program applications across the DigiNorth ecosystem."
    else:
        assigned, cases, followups = s.ambassador_records(workspace)
        records = {"assigned": assigned, "cases": cases, "followups": followups}
        grants = set(workspace.people_grants.values_list("capability", flat=True))
        upcoming = s.upcoming(followups)
        resolved = cases.filter(status__in=[m.CaseStatus.RESOLVED, m.CaseStatus.CLOSED])
        metrics = [
            ("Assigned members", assigned.count(), "Members under your support", "users", "blue", "assigned"),
            ("Active support cases", cases.exclude(status__in=[m.CaseStatus.RESOLVED, m.CaseStatus.CLOSED]).count(),
             "Open support requests", "headset", "blue", "cases"),
            ("Upcoming follow-ups", upcoming.count(), "Scheduled activities", "calendar-days", "blue", "followups"),
            ("Resolved support", resolved.count(), "Resolved or closed cases", "circle-check", "blue", "cases"),
        ]
        recent = [(item.assignment.member.name, item.subject, item.scheduled, "calendar-days") for item in upcoming[:3]]
        chart = s.distribution(assigned, m.SupportStatus.choices)
        side_title, side_tab, chart_title = "Upcoming follow-ups", "followups", "Member support overview"
        heading = "People — Assigned Member Support"
        intro = "Support your assigned members, track their progress and follow up on their needs."

    headings = {"members": "Members", "assigned": "My Assigned Members", "appointments": "Appointments",
                "applications": "Applications", "cases": "Support Cases", "followups": "Follow-ups"}
    tab = request.GET.get("tab", next(iter(records)))
    if tab not in records:
        raise Http404
    filtered, statuses = s.filter_records(workspace, tab, records[tab], request.GET)
    requirements = list(m.Requirement.objects.filter(scope=workspace.scope, role=Role.MEMBER))
    if tab == "members":
        filtered = filter_status(filtered, requirements, workspace.scope, request.GET.get("onboarding", ""))
    if request.GET.get("export") == "csv":
        if m.Capability.EXPORT not in grants or tab not in ("members", "assigned", "appointments", "applications"):
            raise PermissionDenied
        return export_csv(workspace, tab, filtered)
    if tab == "members":
        filtered = s.progress_records(annotated_members(filtered, workspace.scope)).prefetch_related(Prefetch(
            "support_assignments", queryset=active_support().filter(ambassador__scope=workspace.scope),
            to_attr="current_support",
        ))
    if tab == "assigned":
        filtered = filtered.annotate(member_photo=Exists(m.Profile.objects.filter(
            identity_id=OuterRef("member__identity_id"), photo__isnull=False,
        ))).prefetch_related(Prefetch("followups", queryset=s.upcoming(m.FollowUp.objects.all()), to_attr="upcoming"))
        filtered = s.progress_records(filtered, "member__")
    page = Paginator(filtered, 15).get_page(request.GET.get("page"))
    if tab in ("members", "assigned"):
        page.object_list = list(page.object_list)
        for row in page:
            member = row if tab == "members" else row.member
            row.progress = s.member_progress(member, workspace.scope, requirements)
    query = request.GET.copy()
    query.pop("page", None)
    query["tab"] = tab
    export_query = query.copy()
    export_query["export"] = "csv"
    template = "people/directory_panel.html" if request.headers.get("X-People-Fragment") == "records" else "people/directory.html"
    response = render(request, template, {
        **context, "heading": heading, "intro": intro, "metrics": metrics, "management": management,
        "tabs": [(key, headings[key], queryset.count()) for key, queryset in records.items()],
        "tab": tab, "page": page, "statuses": statuses, "role_choices": Role.choices,
        "ambassadors": eligible_ambassadors(workspace) if tab == "members" else (),
        "onboarding_statuses": STATUSES,
        "programs": m.ProgramReference.objects.filter(scope=workspace.scope).order_by("name"),
        "scope_label": workspace.get_scope_display(),
        "query": query.urlencode(), "export_query": export_query.urlencode(),
        "can_export": m.Capability.EXPORT in grants and tab in ("members", "assigned", "appointments", "applications"),
        "can_edit": m.Capability.MEMBERS in grants, "can_invite": m.Capability.INVITE in grants,
        "can_appoint": bool(service.appointment_roles(workspace)),
        "recent": recent, "side_title": side_title, "side_tab": side_tab, "chart_title": chart_title,
        "chart_total": chart[0], "chart_items": chart[1],
    })
    response["Vary"] = "X-People-Fragment"
    return response


def export_csv(workspace, tab, records):
    fields = {
        "members": (("Member ID", "Name", "Program", "Status"), lambda r: (r.reference, r.name, r.program or "", r.get_status_display())),
        "assigned": (("Member ID", "Name", "Support status"), lambda r: (r.member.reference, r.member.name, r.get_status_display())),
        "appointments": (("Reference", "Person", "Role", "Status"), lambda r: (r.pk, label(r.assignment.identity), r.assignment.get_role_display(), r.get_status_display())),
        "applications": (("Reference", "Program", "Status"), lambda r: (r.pk, r.program, r.get_status_display())),
    }
    header, transform = fields[tab]
    response = HttpResponse(content_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="people-{tab}.csv"',
    })
    writer = csv.writer(response)
    writer.writerow(header)
    for item in records.iterator(chunk_size=500):
        row = []
        for value in transform(item):
            text = str(value)
            stripped = text.lstrip()
            dangerous = text[:1] in ("\t", "\r", "\n") or bool(stripped and stripped[0] in "=+-@＝＋－＠")
            row.append("'" + text if dangerous else text)
        writer.writerow(row)
    service.record(workspace, "export", 0, current={"tab": tab})
    return response


@people_view
@require_safe
def photo(request, context, pk=None):
    workspace = context["workspace"]
    identity = workspace.identity if pk is None else get_object_or_404(visible_members(workspace), pk=pk).identity
    raw = m.Profile.objects.filter(identity=identity, photo__isnull=False).values_list("photo", flat=True).first()
    if not raw:
        raise Http404
    return HttpResponse(bytes(raw), content_type="image/jpeg", headers={
        "X-Content-Type-Options": "nosniff", "Content-Disposition": "inline; filename=profile-photo.jpg",
    })


@people_view
@require_safe
def member_detail(request, context, pk):
    workspace = context["workspace"]
    member = get_object_or_404(annotated_members(visible_members(workspace), workspace.scope), pk=pk)
    profile = m.Profile.objects.filter(identity=member.identity).defer("photo").first() or m.Profile(identity=member.identity)
    actions = []
    history, support, applications, participation, invitations = (), (), (), (), ()
    verifier = None
    if workspace.role == Role.AMBASSADOR:
        verifier = workspace
        assignment = get_object_or_404(assignments(workspace), member=member)
        support = (assignment,)
        actions = [link("Create support case", "case-new", assignment.pk),
                   link("Schedule follow-up", "follow-new", assignment.pk),
                   link("Update support status", "support-status", assignment.pk)]
    elif workspace.role == Role.MANAGEMENT:
        grants = set(workspace.people_grants.values_list("capability", flat=True))
        if m.Capability.MEMBERS in grants:
            verifier = workspace
            actions.append(link("Edit membership", "member-edit", pk))
            if m.Requirement.objects.filter(scope=workspace.scope, source=m.Requirement.Source.REVIEW).exists():
                actions.append(link("Record onboarding review", "requirement-review", pk))
        if m.Capability.SUPPORT in grants:
            actions.append(link("Assign member support", "assign", pk))
        if service.appointment_roles(workspace) and member.identity_id != workspace.identity_id:
            actions.append(link("New appointment", "appoint", pk))
    details = [("Membership", member.get_status_display()), ("Operational area", member.get_scope_display()),
               ("Program", member.program or "Unassigned"),
               ("Track", member.track or "Unassigned"), ("Joined", member.joined),
               ("Account activated", member.activated_at)]
    escalations, member_appointments = (), ()
    if workspace.role == Role.MANAGEMENT:
        _, appointments, scoped_apps, _ = s.management_records(workspace)
        member_appointments = appointments.filter(assignment__identity=member.identity)
        applications = scoped_apps.filter(applicant=member.identity).order_by("-submitted", "-pk")
        support = member.support_assignments.filter(ambassador__scope=workspace.scope, ambassador__role=Role.AMBASSADOR)
        support = support.select_related("ambassador__identity__user").order_by("-active", "-started_at", "-pk")
        events = m.AuditEvent.objects.filter(actor__scope=workspace.scope, target=member.pk,
            action__in=("member-edit", "assign", "requirement-review", "onboarding_completed", "onboarding_progress"),
        ).select_related("actor__identity__user").order_by("-created", "-pk")
        history = [(event.created, label(event.actor.identity), member_activity(event)) for event in events]
        if m.Capability.INVITE in grants:
            invitations = m.Invitation.objects.filter(
                person=member, scope=workspace.scope, account=member.identity,
            ).defer("token_hash", "idempotency_key").order_by("-created")
        enrollments = operational_records(workspace, "enrollment").filter(member=member).order_by("-created")
        registrations = operations.Registration.objects.filter(
            meeting__in=operational_records(workspace, "meeting"), participant__identity=member.identity,
            participant__scope=workspace.scope,
        ).select_related("meeting", "attendance").order_by("-meeting__starts", "-pk")
        participation = [(row.cohort.title, "Completed" if row.completed else "Enrolled", row.created)
                         for row in enrollments]
        participation += [(row.meeting.title, "Attended" if getattr(row, "attendance", None) and row.attendance.present
                           else "Registered", row.meeting.starts) for row in registrations]
        if m.Capability.MEMBERS in grants:
            details += [("Email", member.identity.email), ("Phone", profile.phone), ("Location", profile.location),
                        ("Occupation", profile.occupation), ("Biography", profile.biography),
                        ("Skills", profile.skills), ("Interests", profile.interests),
                        ("Institution", profile.institution), ("Education", profile.education),
                        ("Current roles", ", ".join(role.get_role_display() for role in member.identity.scoped_roles))]
        if m.Capability.SUPPORT in grants:
            escalations = m.SupportCase.objects.filter(
                assignment__member=member, assignment__ambassador__scope=workspace.scope,
                status=m.CaseStatus.ESCALATED,
            )
    return render(request, "people/detail.html", {
        **context, "heading": member.name, "intro": member.reference, "member": member,
        "onboarding": service.onboarding(member, profile, workspace.scope, actor=verifier), "actions": actions,
        "details": details, "escalations": escalations, "member_appointments": member_appointments,
        "support": support, "history": history, "applications": applications, "participation": participation,
        "invitations": invitations, "management_member": workspace.role == Role.MANAGEMENT,
        "can_end_assignment": workspace.role == Role.MANAGEMENT and m.Capability.SUPPORT in grants,
        "can_view_applications": workspace.role == Role.MANAGEMENT and m.Capability.REVIEW in grants,
        "can_view_invitations": workspace.role == Role.MANAGEMENT and m.Capability.INVITE in grants,
    })


def member_activity(event):
    if event.action == "member-edit":
        statuses = dict(m.MembershipStatus.choices)
        previous = statuses.get(event.previous.get("status"), "Unknown")
        current = statuses.get(event.current.get("status"), "Unknown")
        change = f"Membership updated ({previous} → {current})"
    elif event.action == "assign":
        change = "Ambassador assigned" if event.current.get("active") else "Ambassador assignment ended"
    else:
        change = {"requirement-review": "Onboarding review updated", "onboarding_completed": "Onboarding activity verified",
                  "onboarding_progress": "Onboarding progress updated"}[event.action]
    return f"{change}. {event.reason}" if event.reason else change


@people_view
@require_safe
def record_detail(request, context, kind, pk):
    workspace = context["workspace"]
    actions, history, documents = [], [], []
    if kind in ("case", "followup"):
        management_escalation = workspace.role == Role.MANAGEMENT and kind == "case"
        if management_escalation:
            require(workspace, Role.MANAGEMENT, m.Capability.SUPPORT)
            cases = m.SupportCase.objects.filter(
                assignment__member__in=memberships(workspace),
                assignment__ambassador__scope=workspace.scope, status=m.CaseStatus.ESCALATED,
            )
        else:
            require(workspace, Role.AMBASSADOR)
            _, cases, followups = s.ambassador_records(workspace)
        if kind == "case":
            item = get_object_or_404(cases, pk=pk)
            details = [("Description", item.description), ("Priority", item.get_priority_display()),
                       ("Created", item.created), ("Last update", item.updated), ("Next action", item.next_action)]
            if not management_escalation:
                history = [(note.created, label(note.author.identity), note.body)
                           for note in item.notes.select_related("author__identity__user").order_by("created")]
                actions = [link("Add note or update status", "case-update", item.pk)]
        else:
            item = get_object_or_404(followups, pk=pk)
            details = [("Scheduled", item.scheduled), ("Outcome", item.outcome)]
            if item.status == m.FollowStatus.SCHEDULED:
                actions = [link("Reschedule", "follow-edit", pk), link("Record outcome", "follow-outcome", pk)]
        details += [("Member", item.assignment.member.name), ("Ambassador", label(item.assignment.ambassador.identity))]
        heading = item.subject
    elif kind in ("appointment", "application"):
        require(workspace, Role.MANAGEMENT)
        _, appointments, apps, grants = s.management_records(workspace)
        if kind == "application":
            require(workspace, Role.MANAGEMENT, m.Capability.REVIEW)
            item = get_object_or_404(apps, pk=pk)
            heading = f"Application {item.pk}"
            documents = item.documents.defer("data").order_by("pk")
            details = [("Applicant", label(item.applicant)), ("Program", item.program), ("Submitted", item.submitted),
                       ("Reviewer", label(item.reviewer.identity) if item.reviewer else "Unassigned"),
                       ("Statement", item.statement), ("Last update", item.updated)]
            if item.onboarding_requested:
                details.append(("Program onboarding handoff", item.onboarding_requested))
            if service.APPLICATION_TRANSITIONS.get(item.status):
                actions = [link("Review application", "decision", pk)]
        else:
            item = get_object_or_404(appointments, pk=pk)
            heading = label(item.assignment.identity)
            details = [("Role", item.assignment.get_role_display()), ("Scope", item.assignment.get_scope_display()),
                       ("Responsibility", item.responsibility), ("Reason", item.reason), ("Appointed", item.appointed),
                       ("Effective", item.effective), ("Expires", item.expires_on),
                       ("Appointed by", label(item.appointed_by.identity))]
            if (item.assignment.role in service.appointment_roles(workspace)
                    and item.assignment.identity_id != workspace.identity_id
                    and service.APPOINTMENT_TRANSITIONS.get(item.status)):
                actions = [link("Update appointment", "appointment-update", pk)]
        history = [(event.created, label(event.actor.identity),
                    " · ".join(str(value) for value in (event.previous.get("status"), event.current.get("status"),
                                                        event.reason, event.current.get("evidence")) if value))
                   for event in m.AuditEvent.objects.filter(action=kind, target=pk, actor__scope=workspace.scope)
                   .select_related("actor__identity__user").order_by("-created", "-pk")]
    else:
        raise Http404
    return render(request, "people/detail.html", {
        **context, "heading": heading, "intro": item.display_status if kind == "appointment" else item.get_status_display(),
        "details": details,
        "actions": actions, "history": history, "documents": documents,
    })



@people_view
@require_safe
def application_document(request, context, pk):
    workspace = context["workspace"]
    require(workspace, Role.MANAGEMENT, m.Capability.REVIEW)
    applications = s.management_records(workspace)[2]
    document = get_object_or_404(m.ApplicationDocument, pk=pk, application__in=applications)
    return HttpResponse(bytes(document.data), content_type="application/octet-stream", headers={
        "Content-Disposition": f'attachment; filename="application-document-{document.pk}.pdf"',
        "X-Content-Type-Options": "nosniff",
    })
