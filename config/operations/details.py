from django.urls import reverse
from django.utils import timezone

from config.accounts.models import Role
from config.people.models import Application, ApplicationStatus

from . import models as m, policies as p, services as s
from .screens import action_link, row_link


def describe(workspace, kind, item):
    fields, links, actions, history, files = [], [], [], [], []
    management = workspace.role == Role.MANAGEMENT

    def action(label, op):
        actions.append(action_link(label, kind, op, item.pk))

    def related(child_kind, query):
        links.extend((str(row), row_link(child_kind, row)) for row in query[:30])

    if kind == "task":
        fields = [("Reference", item.reference), ("Operational area", item.get_scope_display()),
                  ("Description", item.description), ("Instructions", item.instructions), ("Expected deliverable", item.deliverable),
                  ("Assigned to", p.actor_name(item.assignee)), ("Reviewer", p.actor_name(item.reviewer) if item.reviewer else "Not assigned"),
                  ("Due", item.due), ("Priority", item.get_priority_display()), ("Status", item.get_status_display()),
                  ("Start date", item.starts), ("Assigned date", item.assigned), ("Progress", f"{item.progress}%"),
                  ("Deadline", item.deadline_condition), ("Completed", item.completed)]
        for origin, parent in (("meeting", item.meeting), ("cohort", item.cohort), ("project", item.project),
                               ("campaign", item.campaign), ("partnership", item.partnership), ("task", item.depends_on)):
            if parent and p.records(workspace, origin).filter(pk=parent.pk).exists():
                links.append((str(parent), row_link(origin, parent)))
        private = p.can_view_work(workspace, item)
        if private:
            files.extend(item.files.defer("data"))
        submissions = (item.submissions.prefetch_related("reviews", "files").order_by("-version") if private else ())
        for submission in submissions:
            title = f"Version {submission.version} · {submission.get_status_display()}"
            if submission.title:
                title += f" · {submission.title}"
            content = [submission.notes, submission.comments]
            if submission.period_start and submission.period_end:
                content.append(f"Reporting period {submission.period_start} to {submission.period_end}")
            for label, value in (("Achievements", submission.achievements), ("Challenges", submission.challenges),
                                 ("Next actions", submission.next_actions)):
                if value:
                    content.append(f"{label} — {value}")
            history.append((title, "\n".join(value for value in content if value), submission.created))
            if submission.link:
                links.append((f"Submission {submission.version} link", submission.link))
            files.extend(submission.files.all())
            history.extend((f"{review.get_status_display()} · {p.actor_name(review.reviewer)}", review.feedback, review.created)
                           for review in submission.reviews.all())
        if private:
            blockers = item.blockers.select_related("opened_by__identity__user", "owner__identity__user")
            if not p.can_manage_task(workspace, item):
                blockers = blockers.filter(opened_by=workspace)
            for blocker in blockers:
                label = blocker.title or "Blocker"
                history.append((f"{label} · {'Resolved' if blocker.resolved else 'Open'}",
                                "\n".join(filter(None, [p.actor_name(blocker.opened_by), blocker.description, blocker.impact])),
                                blocker.created))
                if blocker.resolved:
                    history.append(("Blocker resolution", f"{p.actor_name(blocker.owner) + chr(10) if blocker.owner_id else ''}{blocker.resolution}", blocker.resolved))
        if item.assignee_id == workspace.pk:
            if item.status in m.Task.ACCEPTS_WORK and (not item.starts or item.starts <= timezone.now()):
                if item.status == m.Task.Status.ASSIGNED:
                    action("Start work", "start")
                action("Update progress", "progress")
                action("Submit activity report" if item.report else "Submit work", "submit")
                action("Report blocker", "blocker")
        if p.can_review(workspace, item) and item.status in s.WORK_TRANSITIONS:
            action("Review activity report" if item.report else "Review work", "review")
        if p.can_manage_task(workspace, item):
            if item.blockers.filter(resolved__isnull=True).exists():
                action("Resolve blocker", "resolve")
            if item.status not in (m.Task.Status.APPROVED, m.Task.Status.CANCELLED, m.Task.Status.ARCHIVED):
                action("Edit task", "edit")
                action("Change deadline", "deadline")
                action("Cancel task", "cancel")
            elif item.status != m.Task.Status.ARCHIVED:
                action("Archive task", "archive")
            if item.status == m.Task.Status.DRAFT:
                action("Publish assignment", "publish")
            if item.status in (m.Task.Status.DRAFT, m.Task.Status.ASSIGNED, m.Task.Status.PROGRESS) and not item.enrollment_id and not item.submissions.exists():
                action("Reassign task", "reassign")
    elif kind == "meeting":
        fields = [("Reference", item.reference), ("Purpose", item.purpose), ("Type", item.meeting_type),
                  ("Format", item.get_format_display()), ("Status", item.get_status_display()),
                  ("Organiser", p.actor_name(item.created_by)), ("Starts", item.starts),
                  ("Ends", item.ends), ("Location", item.location), ("Agenda", item.agenda), ("Published summary", item.summary)]
        if item.online_url and not item.cancelled and item.ends > timezone.now():
            links.append(("Join online meeting", item.online_url))
        decisions = item.decisions.all() if p.can_manage(workspace, "meetings") else item.decisions.filter(published=True)
        history = [("Decision", decision.text, decision.created) for decision in decisions]
        related("task", p.records(workspace, "task").filter(meeting=item))
        if p.can_manage(workspace, "meetings"):
            fields.append(("Confidential minutes", item.minutes))
            action("Edit meeting", "edit")
            if not item.cancelled:
                action("Invite participant", "invite")
                action("Record decision", "decision")
                if p.can_manage(workspace, "work") and decisions.filter(task__isnull=True).exists():
                    action("Create task from decision", "action-task")
        registration = item.registrations.filter(participant=workspace).select_related("attendance").first()
        if registration and not item.cancelled and item.starts > timezone.now():
            action("Respond to invitation", "respond")
        if not item.cancelled and item.starts > timezone.now() and not (registration and registration.confirmed):
            action("Confirm participation", "register")
        if registration:
            fields.append(("Participation", "Confirmed" if registration.confirmed else "Invited"))
            if hasattr(registration, "attendance"):
                fields.append(("Attendance", "Present" if registration.attendance.present else "Absent"))
        if p.can_coordinate(workspace, item):
            action("Record coordination note", "coordination")
            for note in item.coordination_notes.prefetch_related("files").order_by("-created")[:30]:
                history.append((note.get_category_display(), note.notes, note.created))
                files.extend(note.files.all())
            for row in item.registrations.select_related("participant__identity__user", "attendance")[:100]:
                attendance = getattr(row, "attendance", None)
                fields.append((p.actor_name(row.participant), ("Present" if attendance.present else "Absent") if attendance else "Attendance not recorded"))
            if not item.cancelled and item.starts <= timezone.now() and item.registrations.exists():
                action("Record attendance", "attendance")
    elif kind == "program":
        fields = [("Name", item.name), ("Academy admission required", "Yes" if item.academy else "No")]
        related("version", p.records(workspace, "version").filter(program=item))
        if p.can_manage(workspace, "programs"):
            actions.append(action_link("New program version", "version", "create"))
    elif kind == "stage":
        fields = [("Stage", item.name), ("Position", item.position), ("Completion", "Yes" if item.completed else "No"),
                  ("Incubation", "Yes" if item.incubation else "No")]
    elif kind == "catalog":
        fields = [("Objectives", item.objectives), ("Eligibility", item.eligibility)]
        applications = Application.objects.filter(applicant=workspace.identity, program=item.program).order_by("-pk")
        for application in applications[:10]:
            fields.append((f"Application {application.pk}", application.get_status_display()))
        if not applications.exclude(status=ApplicationStatus.DRAFT).exists():
            action("Apply for program", "apply")
    elif kind == "version":
        fields = [("Objectives", item.objectives), ("Eligibility", item.eligibility),
                  ("Tracks", ", ".join(map(str, item.track_set.all())))]
        for phase in item.phase_set.prefetch_related("requirements"):
            fields.append((str(phase), "\n".join(requirement.title for requirement in phase.requirements.all())))
        related("cohort", p.records(workspace, "cohort").filter(version=item))
        if p.can_manage(workspace, "programs"):
            action("Change program availability", "version-status")
        if p.can_manage(workspace, "programs") and not m.Enrollment.objects.filter(cohort__version=item).exists():
            action("Add track", "track")
            action("Add phase", "phase")
            if item.phase_set.exists():
                action("Add requirement", "requirement")
            actions.append(action_link("Add resource", "resource", "create"))
    elif kind == "resource":
        fields = [("Program", item.version), ("Title", item.title), ("Category", item.get_category_display()),
                  ("Description", item.description), ("Published", "Yes" if item.published else "No")]
        if item.external_url:
            links.append(("Open resource link", item.external_url))
        elif item.file:
            links.append(("Download resource", reverse("operations:resource-download", args=[item.pk])))
        if p.can_manage(workspace, "programs"):
            action("Edit resource", "edit")
    elif kind == "cohort":
        fields = [("Program", item.version), ("Objectives", item.version.objectives), ("Starts", item.starts),
                  ("Ends", item.ends), ("Capacity", item.capacity), ("Status", item.get_status_display())]
        related("enrollment", p.records(workspace, "enrollment").filter(cohort=item))
        if workspace.role == Role.AMBASSADOR or p.can_manage(workspace, "programs"):
            action("Record coordination note", "coordination")
            for note in item.coordination_notes.prefetch_related("files").order_by("-created")[:30]:
                history.append((note.get_category_display(), note.notes, note.created))
                files.extend(note.files.all())
        if p.can_manage(workspace, "programs"):
            action("Edit cohort", "edit")
            if item.version.active and item.status != "closed" and item.enrollments.count() < item.capacity:
                action("Enroll member", "enroll")
    elif kind == "enrollment":
        fields = [("Cohort", item.cohort.title), ("Program", item.cohort.version), ("Track", item.track),
                  ("Objectives", item.cohort.version.objectives), ("Approved completion", item.completed)]
        for entry in item.phases.select_related("phase").prefetch_related("decisions"):
            states, progress, _ = s.phase_progress(entry)
            fields.append((entry.phase.name, f"{progress}%" if progress is not None else "Requirements not configured"))
            fields.extend((requirement.title, "Complete" if met else "Outstanding") for requirement, met in states)
            history.extend(("Approved" if change.approved else "Returned", change.reason, change.created) for change in entry.decisions.all())
        related("task", p.records(workspace, "task").filter(enrollment=item))
        if p.can_manage(workspace, "programs") and not item.completed and item.member.identity_id != workspace.identity_id:
            action("Review progression", "progress")
    elif kind == "idea":
        fields = [("Problem", item.problem), ("Solution", item.solution), ("Intended users", item.audience),
                  ("Local relevance", item.relevance), ("Resources", item.resources), ("Skills", item.skills),
                  ("Duration", item.duration), ("Commitment", item.commitment), ("Status", item.get_status_display())]
        history = [(review.get_decision_display(), f"{review.criteria}\n{review.notes}", review.created) for review in item.reviews.all()]
        files.extend(item.files.all())
        if item.created_by_id == workspace.pk and item.status in (m.Idea.Status.DRAFT, m.Idea.Status.CLARIFY):
            action("Revise idea", "revise")
        if p.can_manage(workspace, "innovation"):
            if item.status in s.IDEA_TRANSITIONS:
                action("Evaluate idea", "evaluate")
            if item.status == m.Idea.Status.APPROVED and not hasattr(item, "project"):
                action("Convert to project", "convert")
        if hasattr(item, "project") and p.records(workspace, "project").filter(pk=item.project.pk).exists():
            links.append(("Open linked project", row_link("project", item.project)))
    elif kind == "project":
        fields = [("Objectives", item.objectives), ("Stage", item.stage), ("Lead", p.actor_name(item.lead)),
                  ("Mentor", p.actor_name(item.mentor) if item.mentor else "Unassigned")]
        participants = item.roster.select_related("participant__identity__user")
        if not management:
            participants = participants.filter(ended__isnull=True)
        fields.extend((p.actor_name(row.participant), row.responsibility + (" · Ended" if row.ended else "")) for row in participants)
        milestones = list(item.milestones.order_by("due")[:30])
        for milestone in milestones:
            fields.append((milestone.title, f"{timezone.localtime(milestone.due):%d %b %Y} · {milestone.outcome or milestone.deliverable}"))
            if p.can_manage(workspace, "work"):
                actions.append((f"Assign work for {milestone.title}",
                                reverse("operations:action", args=["task", "create", 0], query={"milestone": milestone.pk})))
        related("task", p.records(workspace, "task").filter(project=item))
        history.extend((update.get_category_display(), update.notes, update.created) for update in item.updates.order_by("-created")[:25])
        action("Record project update", "project-update")
        links.extend((label, url) for label, url in [("Repository", item.repository), ("Demonstration", item.demo_url)] if url)
        if p.can_manage(workspace, "innovation"):
            action("Edit project", "edit")
            action("Add team member", "team")
            if item.roster.filter(ended__isnull=True).exists():
                action("End team membership", "end-team")
            action("Add milestone", "milestone")
            if any(not milestone.approved for milestone in milestones):
                action("Review milestone", "milestone-review")
            action("Change stage", "stage")
    elif kind == "campaign":
        fields = [("Objectives", item.objectives), ("Audience", item.audience), ("Location", item.location),
                  ("Starts", item.starts), ("Ends", item.ends), ("Status", item.get_status_display())]
        activities = item.activities.prefetch_related("files")
        if not management:
            activities = activities.filter(ambassador=workspace)
        for activity in activities:
            history.append((activity.title + (" · Verified" if activity.verified else " · Pending verification"), activity.notes, activity.occurred))
            files.extend(activity.files.all())
        related("task", p.records(workspace, "task").filter(campaign=item))
        if workspace.role == Role.AMBASSADOR:
            action("Record outreach", "outreach")
            action("Record invitation", "campaign-invite")
        if p.can_manage(workspace, "community"):
            fields.append(("Recorded invitations", item.invitations.count()))
            action("Edit campaign", "edit")
            if activities.filter(verified=False).exists():
                action("Verify outreach", "verify")
    elif kind == "partnership":
        fields = [("Organisation", item.title), ("Contact", item.contact), ("Owner", p.actor_name(item.owner)),
                  ("Purpose", item.purpose), ("Commitments", item.commitments), ("Status", "Active" if item.active else "Inactive")]
        if p.can_manage(workspace, "community"):
            action("Edit partnership", "edit")
        related("task", p.records(workspace, "task").filter(partnership=item))
        if p.can_manage(workspace, "work"):
            actions.append(("Assign follow-up", reverse("operations:action", args=["task", "create", 0], query={"partnership": item.pk})))
    else:
        fields = [("Details", item.body), ("Organisation", item.organisation), ("Eligibility", item.eligibility),
                  ("Deadline", item.deadline), ("Publication", item.published)]
        if item.external_url:
            links.append(("Visit opportunity", item.external_url))
        if p.can_manage(workspace, "community"):
            action("Edit publication", "edit")
            if item.kind == m.Publication.Kind.OPPORTUNITY:
                action("Record referral", "referral")
                history.extend(("Referral", f"{referral.member}: {referral.outcome}", referral.created)
                               for referral in item.referrals.select_related("member__identity__user").order_by("-created")[:30])
    return {"fields": fields, "links": links, "actions": actions, "history": history, "files": files}

