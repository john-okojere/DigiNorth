from calendar import Calendar
from datetime import date, timedelta

from django.db.models import Count, Q, Sum
from django.urls import reverse
from django.utils import timezone

from config.accounts.models import Role
from . import models as m, policies as p

DESCRIPTIONS = {
    "work": ("Manage your tasks, assignments and submissions.", "Manage assigned tasks, reports and operational responsibilities.",
             "Oversee assignments, submissions, reviews and blockers across your scope."),
    "meetings": ("View upcoming meetings and published updates.", "Coordinate assigned events and record attendance.",
                 "Plan meetings, track attendance and turn decisions into assigned work."),
    "programs": ("Explore your programs, cohorts and learning progress.", "Coordinate assigned cohorts and monitor participant progress.",
                 "Manage program versions, cohorts, enrollment and progression."),
    "innovation": ("Submit ideas, collaborate on projects and track milestones.", "Support assigned projects and milestones.",
                   "Review ideas, manage project teams and track the development pipeline."),
    "community": ("Stay informed and discover opportunities.", "Manage assigned outreach and record engagement.",
                  "Oversee campaigns, partnerships, announcements and opportunities."),
    "insights": ("Track your learning, participation and approved work.", "Measure your assigned work, outreach and support activity.",
                 "Review scoped operational performance, outcomes and audit history."),
}
DESCRIPTIONS = {module: dict(zip(Role.values, descriptions)) for module, descriptions in DESCRIPTIONS.items()}


def row_link(kind, row):
    return reverse("operations:detail", args=[kind, row.pk])


def action_link(label, kind, op, pk=0):
    return label, reverse("operations:action", args=[kind, op, pk])


def summary(label, value, icon, module, **query):
    url = reverse("people:index") if module == "people" else reverse("operations:index", args=[module], query=query)
    return label, value, icon, url


def metric_ratio(top, bottom):
    return f"{100 * top // bottom}%" if bottom else "Not measured"


def record_row(kind, item):
    description, status = "", ""
    if kind == "task":
        due = f"Due {timezone.localtime(item.due):%d %b %Y}" if item.due else "No deadline"
        description = f"{item.reference} · {item.progress}% · {p.actor_name(item.assignee)} · {due}"
        status = item.get_status_display() + (" · Overdue" if item.overdue else "")
    elif kind == "meeting":
        description = f"{timezone.localtime(item.starts):%a, %d %b · %H:%M} · {p.actor_name(item.created_by)}"
        status = "Cancelled" if item.cancelled else "Upcoming" if item.starts > timezone.now() else "Past"
    elif kind == "enrollment":
        description = item.track.name if item.track else item.cohort.version.program.name
        status = "Complete" if item.completed else "Enrolled"
    elif kind == "cohort":
        description = f"{item.version} · {item.starts:%d %b %Y}"
        status = item.get_status_display()
    elif kind == "idea":
        description, status = item.problem[:130], item.get_status_display()
    elif kind == "project":
        description, status = p.actor_name(item.lead), item.stage.name
    elif kind == "campaign":
        description = f"{item.starts:%d %b} to {item.ends:%d %b} · {item.location or item.audience}"
        status = item.get_status_display()
    elif kind == "publication":
        description = item.organisation or item.body[:120]
        status = "Archived" if item.archived else "Published" if item.published and item.published <= timezone.now() else "Scheduled" if item.published else "Draft"
    else:
        description = getattr(item, "purpose", "") or getattr(item, "objectives", "")
    return {"title": str(item), "description": description[:160], "status": status, "url": row_link(kind, item)}


def work(workspace):
    management = workspace.role == Role.MANAGEMENT
    visible_tasks = p.records(workspace, "task")
    tasks = visible_tasks if management else visible_tasks.filter(assignee=workspace)
    pending = tasks.filter(status__in=[m.Task.Status.ASSIGNED, m.Task.Status.REVISION])
    progress = tasks.filter(status=m.Task.Status.PROGRESS)
    approved = tasks.filter(m.Task.COMPLETED).count()
    eligible = tasks.filter(m.Task.COUNTABLE)
    review = tasks.filter(status__in=[m.Task.Status.SUBMITTED, m.Task.Status.REVIEW])
    open_tasks = tasks.exclude(status__in=m.Task.INACTIVE)
    overdue = open_tasks.filter(due__lt=timezone.now())
    primary = "Task assignments" if management else "Assigned tasks" if workspace.role == Role.AMBASSADOR else "My tasks"
    tabs = {"tasks": (primary, "task", tasks),
            "submissions": ("Submissions", "task", tasks.filter(submissions__isnull=False).distinct())}
    metrics = [summary("Total tasks" if management else "Assigned tasks", tasks.count(), "clipboard-list", "work"),
               summary("In progress", progress.count(), "loader", "work", status="progress"),
               summary("Approved", approved, "circle-check", "work", status="approved")]
    if management:
        blockers = tasks.filter(blockers__resolved__isnull=True, blockers__isnull=False).distinct()
        tabs.update(review=("Review queue", "task", review), blockers=("Blockers", "task", blockers),
                    reports=("Activity reports", "task", tasks.filter(report=True)))
        metrics += [summary("Assigned", tasks.filter(status=m.Task.Status.ASSIGNED).count(), "clipboard-list", "work", status="assigned"),
                    summary("Revision required", tasks.filter(status=m.Task.Status.REVISION).count(), "file-check", "work", status="revision"),
                    summary("Pending reports", review.filter(report=True).count(), "file-check", "work", tab="reports", status="awaiting"),
                    summary("Pending review", review.count(), "file-check", "work", tab="review"),
                    summary("Overdue", overdue.count(), "timer", "work", status="overdue"),
                    summary("Outstanding blockers", blockers.count(), "circle-alert", "work", tab="blockers")]
    else:
        metrics.append(summary("Pending", pending.count(), "clock", "work", status="pending"))
        tabs["team"] = ("Shared team tasks", "task", visible_tasks.filter(team_visible=True).exclude(assignee=workspace))
        tabs["feedback"] = ("Feedback", "task", tasks.filter(submissions__reviews__isnull=False).distinct())
        if workspace.role == Role.AMBASSADOR:
            tabs["oversight"] = ("Work to review", "task", visible_tasks.filter(reviewer=workspace).exclude(assignee=workspace))
            tabs["reports"] = ("Reports", "task", tasks.filter(report=True))
            if p.can_manage(workspace, "work"):
                tabs["created"] = ("Tasks I manage", "task", visible_tasks.filter(created_by=workspace))
    side = {"title": "Task progress", "chart": [("Approved", approved), ("Outstanding", eligible.count() - approved)],
            "links": [record_row("task", item) for item in open_tasks.order_by("due")[:5]],
            "link_title": "Open deadlines", "center": metric_ratio(approved, eligible.count()) if eligible.exists() else ""}
    if management:
        today = timezone.localdate()
        first = today - timedelta(days=27)
        counts = dict(tasks.filter(completed__date__range=(first, today)).order_by().values("completed__date")
                      .annotate(count=Count("pk")).values_list("completed__date", "count"))
        if counts:
            side["trend"] = [
                ((first + timedelta(days=start)).strftime("%d %b"),
                 sum(counts.get(first + timedelta(days=offset), 0) for offset in range(start, start + 7)))
                for start in range(0, 28, 7)
            ]
    return tabs, metrics, side, [action_link("Create task", "task", "create")] if p.can_manage(workspace, "work") else []


def meetings(workspace):
    now = timezone.now()
    rows = p.records(workspace, "meeting")
    upcoming = rows.filter(starts__gte=now, cancelled=False)
    past = rows.filter(starts__lt=now, cancelled=False)
    expected = m.Registration.objects.filter(meeting__in=past, expected=True)
    if workspace.role != Role.MANAGEMENT:
        expected = expected.filter(Q(participant=workspace) | Q(meeting__coordinators=workspace)).distinct()
    tabs = {"upcoming": ("Upcoming meetings", "meeting", upcoming), "past": ("Past meetings", "meeting", past),
            "all": ("All meetings", "meeting", rows)}
    if workspace.role == Role.AMBASSADOR:
        tabs["assigned"] = ("Assigned events", "meeting", rows.filter(coordinators=workspace))
    if workspace.role == Role.MANAGEMENT:
        tabs["decisions"] = ("Meetings with decisions", "meeting", rows.filter(decisions__isnull=False).distinct())
    today = timezone.localdate()
    metrics = [summary("Total meetings", rows.count(), "calendar-days", "meetings", tab="all"),
               summary("This month", rows.filter(starts__year=today.year, starts__month=today.month).count(), "calendar-range", "meetings", tab="all"),
               summary("Upcoming", upcoming.count(), "calendar-clock", "meetings"),
               summary("Attendance rate", metric_ratio(expected.filter(attendance__present=True).count(), expected.count()), "circle-check", "meetings", tab="past")]
    return tabs, metrics, {"title": "Meeting calendar"}, [action_link("Schedule meeting", "meeting", "create")] if p.can_manage(workspace, "meetings") else []


def programs(workspace):
    manager = workspace.role == Role.MANAGEMENT
    cohorts, enrolled, versions = (p.records(workspace, kind) for kind in ("cohort", "enrollment", "version"))
    complete, total = enrolled.filter(completed__isnull=False).count(), enrolled.count()
    tabs = {"enrollment": ("My programs", "enrollment", enrolled),
            "catalog": ("Available programs", "catalog", p.records(workspace, "catalog"))} if workspace.role == Role.MEMBER else {
        "cohorts": ("Cohorts" if manager else "Assigned cohorts", "cohort", cohorts),
        "enrollment": ("Progression reviews" if manager else "Participants", "enrollment", enrolled),
    }
    if manager:
        tabs = {"programs": ("Programs", "program", p.records(workspace, "program")), "versions": ("Versions", "version", versions),
                "resources": ("Resources", "resource", p.records(workspace, "resource")), **tabs}
    metrics = [summary("Programs", versions.values("program").distinct().count(), "graduation-cap", "programs"),
               summary("Active cohorts", cohorts.filter(status="active").count(), "layers", "programs"),
               summary("Participants", total, "users", "programs", tab="enrollment"),
               summary("Approved completion", metric_ratio(complete, total), "circle-check", "programs", tab="enrollment")]
    actions = [action_link("New program", "program", "create"), action_link("New version", "version", "create"), action_link("New cohort", "cohort", "create")]
    if manager:
        actions.append(action_link("New resource", "resource", "create"))
    return tabs, metrics, {"title": "Cohort progress", "chart": [("Complete", complete), ("Still enrolled", total - complete)], "center": metric_ratio(complete, total) if total else ""}, actions if p.can_manage(workspace, "programs") else []


def innovation(workspace):
    manager = workspace.role == Role.MANAGEMENT
    ideas, projects = p.records(workspace, "idea"), p.records(workspace, "project")
    awaiting = ideas.filter(status__in=[m.Idea.Status.SUBMITTED, m.Idea.Status.REVIEW, m.Idea.Status.SHORTLISTED])
    tabs = {"ideas": ("Idea review queue" if manager else "My ideas", "idea", ideas),
            "projects": ("Projects" if manager else "Assigned projects", "project", projects)}
    if workspace.role == Role.AMBASSADOR:
        tabs = {"projects": tabs["projects"], "ideas": tabs["ideas"]}
    metrics = [summary("Ideas", ideas.count(), "lightbulb", "innovation", tab="ideas"),
               summary("Awaiting review", awaiting.count(), "clipboard-list", "innovation", tab="ideas", status="awaiting"),
               summary("Active projects", projects.filter(stage__completed=False).count(), "folder-kanban", "innovation", tab="projects"),
               summary("Completed projects", projects.filter(stage__completed=True).count(), "flag", "innovation", tab="projects")]
    if manager:
        tabs["stages"] = ("Project stages", "stage", p.records(workspace, "stage"))
    side = {"title": "Project pipeline", "chart": list(projects.order_by().values("stage__name").annotate(total=Count("pk")).values_list("stage__name", "total"))}
    actions = [action_link("New project", "project", "create"), action_link("Configure stage", "stage", "create")] if p.can_manage(workspace, "innovation") else (
        [action_link("Submit idea", "idea", "create")] if not manager else [])
    return tabs, metrics, side, actions


def community(workspace):
    manager = workspace.role == Role.MANAGEMENT
    campaigns, publications = p.records(workspace, "campaign"), p.records(workspace, "publication")
    announcements = publications.filter(kind=m.Publication.Kind.ANNOUNCEMENT)
    opportunities = publications.filter(kind=m.Publication.Kind.OPPORTUNITY)
    tabs = {"announcements": ("Announcements", "publication", announcements),
            "opportunities": ("Opportunities", "publication", opportunities)}
    metrics = [summary("Announcements", announcements.count(), "megaphone", "community", tab="announcements"),
               summary("Opportunities", opportunities.count(), "compass", "community", tab="opportunities")]
    if workspace.role != Role.MEMBER:
        tabs = {"campaigns": ("Campaigns" if manager else "My campaigns", "campaign", campaigns), **tabs}
        activities = m.Outreach.objects.filter(campaign__in=campaigns)
        if not manager:
            activities = activities.filter(ambassador=workspace)
        metrics = [summary("Active campaigns", campaigns.filter(status="active").count(), "megaphone", "community"),
                   summary("Outreach activities", activities.count(), "calendar-check", "community"),
                   summary("Verified engagement", activities.filter(verified=True).aggregate(total=Sum("engagements"))["total"] or 0, "users", "community")]
        if manager:
            partners = p.records(workspace, "partnership")
            tabs["partnerships"] = ("Partnerships", "partnership", partners)
            metrics.append(summary("Active partnerships", partners.filter(active=True).count(), "handshake", "community", tab="partnerships"))
    actions = [action_link("New campaign", "campaign", "create"), action_link("New publication", "publication", "create"),
               action_link("New partnership", "partnership", "create")]
    return tabs, metrics, {"title": "Community engagement", "description": "Explore opportunities and follow updates from your workspace."}, actions if p.can_manage(workspace, "community") else []


LISTS = {"work": work, "meetings": meetings, "programs": programs, "innovation": innovation, "community": community}


def listings(workspace, module):
    return LISTS[module](workspace)


def calendar_grid(request, query):
    today = timezone.localdate()
    try:
        selected = date.fromisoformat(request.GET.get("month", "") + "-01")
    except ValueError:
        selected = today.replace(day=1)
    if not 1900 <= selected.year < 9999:
        selected = today.replace(day=1)
    prev = (selected - timedelta(days=1)).replace(day=1)
    following = (selected + timedelta(days=32)).replace(day=1)
    days = set(timezone.localtime(row.starts).day for row in query.filter(
        starts__date__gte=selected, starts__date__lt=following, cancelled=False,
    ))
    return {"title": selected.strftime("%B %Y"), "previous": prev.strftime("%Y-%m"),
            "next": following.strftime("%Y-%m"), "weeks": [[(day, day in days) for day in week]
                for week in Calendar().monthdayscalendar(selected.year, selected.month)]}

