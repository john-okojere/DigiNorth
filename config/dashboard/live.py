from datetime import timedelta

from django.db.models import Count, Exists, OuterRef
from django.urls import reverse
from django.utils import timezone

from config.accounts.models import Role
from config.operations import models as m, policies as p, services as s
from config.people.access import assignments, memberships
from config.people.models import Invitation, Profile
from config.people.onboarding import onboarding


def rate(top, bottom, label):
    return (label, 100 * top // bottom, "blue") if bottom else None


def tile(title, value, description, icon, tone, module, **query):
    url = reverse("people:index") if module == "people" else reverse("operations:index", args=[module], query=query)
    return title, value, description, icon, tone, url


def overview(workspace, period):
    now = timezone.now()
    tasks = p.records(workspace, "task")
    if workspace.role != Role.MANAGEMENT:
        tasks = tasks.filter(assignee=workspace)
    meetings = p.records(workspace, "meeting").filter(cancelled=False)
    upcoming = meetings.filter(starts__gte=now).order_by("starts")
    active = tasks.exclude(status__in=m.Task.INACTIVE)
    approvals = tasks.filter(m.Task.COMPLETED)
    if workspace.role == Role.MEMBER:
        enrollments = p.records(workspace, "enrollment")
        enrollment = enrollments.filter(completed__isnull=True).order_by("-pk").first()
        phase = enrollment.phases.filter(approved__isnull=True).first() if enrollment else None
        percent = s.phase_progress(phase)[1] if phase else None
        next_task = active.order_by("due").first()
        profile = Profile.objects.filter(identity=workspace.identity).defer("photo").first() or Profile(identity=workspace.identity)
        member = memberships(workspace).filter(identity=workspace.identity).first()
        progress = onboarding(member, profile, workspace.scope)
        next_requirement = progress["upcoming"]
        people_url = reverse("people:index", fragment="onboarding")
        return {
            "metrics": [
                tile("Pending tasks", active.count(), "Assigned work remaining", "clipboard-list", "blue", "work"),
                tile("Upcoming meetings", upcoming.count(), "Scheduled meetings", "calendar-days", "sky", "meetings"),
                tile("Active programs", enrollments.filter(completed__isnull=True).count(), "Current enrollments", "graduation-cap", "violet", "programs"),
                tile("Approved tasks", approvals.count(), "Reviewer-approved work", "circle-check", "green", "work", status="approved"),
            ],
            "onboarding": progress,
            "next_title": next_requirement["title"] if next_requirement else next_task.title if next_task else "View your profile",
            "next_url": people_url if next_requirement else reverse("operations:detail", args=["task", next_task.pk]) if next_task else reverse("people:index"),
            "program": str(enrollment.cohort.version.program) if enrollment else "No current enrollment",
            "program_progress": [("Phase requirements", percent, "blue")] if percent is not None else [],
            "activities": [(item.title, item.starts, reverse("operations:detail", args=["meeting", item.pk])) for item in upcoming[:4]],
        }
    if workspace.role == Role.AMBASSADOR:
        campaigns = p.records(workspace, "campaign")
        outreach = m.Outreach.objects.filter(campaign__in=campaigns, ambassador=workspace)
        verified, total = outreach.filter(verified=True).count(), outreach.count()
        return {
            "metrics": [
                tile("Outreach activities", total, "Recorded activities", "megaphone", "blue", "community"),
                tile("Upcoming events", upcoming.count(), "Scheduled meetings", "calendar-days", "sky", "meetings"),
                tile("Assigned tasks", active.count(), "Work in this workspace", "clipboard-list", "violet", "work"),
                tile("Pending reports", active.filter(report=True).count(), "Activity reports in the work queue", "file-check", "green", "work", tab="reports"),
            ],
            "assignments": [(item.title, item.due, reverse("operations:detail", args=["task", item.pk])) for item in active.order_by("due")[:5]],
            "verified": verified, "outreach_total": total, "support_count": assignments(workspace).count(),
            "outreach_percent": 100 * verified // total if total else None,
            "outreach": {
                "labels": ["Verified", "Pending verification"], "values": [verified, total - verified],
                "colors": ["#2563eb", "#bae6fd"],
            } if total else None,
        }
    today = timezone.localdate()
    start = today - timedelta(days=int(period) - 1)
    expected = m.Registration.objects.filter(meeting__in=meetings.filter(starts__lte=now, starts__date__gte=start), expected=True)
    present = expected.filter(attendance__present=True)
    counts = dict(present.order_by().values("meeting__starts__date").annotate(total=Count("pk")).values_list("meeting__starts__date", "total"))
    buckets = list(range(0, int(period), 7 if int(period) > 7 else 1))
    interval = 7 if int(period) > 7 else 1
    eligible = tasks.filter(m.Task.COUNTABLE, required=True, created__date__gte=start)
    enrollments = p.records(workspace, "enrollment")
    pending = tasks.filter(status__in=[m.Task.Status.SUBMITTED, m.Task.Status.REVIEW]).count()
    accepted_invitation = Invitation.objects.filter(
        scope=workspace.scope,
        status=Invitation.Status.ACCEPTED,
        person_id=OuterRef("pk"),
        account_id=OuterRef("identity_id"),
    )
    accepted_members = memberships(workspace).filter(Exists(accepted_invitation)).count()
    return {
        "metrics": [
            tile("Total members", accepted_members, "Members who accepted an invitation", "users", "blue", "people"),
            tile("Active cohorts", p.records(workspace, "cohort").filter(status="active").count(), "Cohorts within scope", "layers", "sky", "programs", tab="cohorts"),
            tile("Active projects", p.records(workspace, "project").filter(stage__completed=False).count(), "Projects in development", "folder-kanban", "violet", "innovation", tab="projects"),
            tile("Pending reviews", pending, "Submitted tasks awaiting review", "clipboard-check", "amber", "work", tab="review"),
        ],
        "trend": {
            "labels": [(start + timedelta(days=offset)).strftime("%d %b") for offset in buckets],
            "values": [sum(counts.get(start + timedelta(days=day), 0) for day in range(offset, min(offset + interval, int(period)))) for offset in buckets],
        } if counts else None,
        "performance": [row for row in [
            rate(present.count(), expected.count(), "Attendance rate"),
            rate(eligible.filter(m.Task.COMPLETED).count(), eligible.count(), "Approved task completion"),
            rate(enrollments.filter(completed__isnull=False).count(), enrollments.count(), "Cohort completion"),
        ] if row],
    }

