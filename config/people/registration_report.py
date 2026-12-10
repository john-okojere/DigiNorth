from django.db.models.functions import Lower
from .models import ApplicantIntake, PortalApplication


def in_progress():
    return ApplicantIntake.objects.filter(application=None).annotate(
        normalized_email=Lower("email")
    ).exclude(normalized_email__in=PortalApplication.objects.values_list(Lower("email"), flat=True))


def registration_counts():
    started = in_progress().count()
    submitted = PortalApplication.objects.count()
    return {"all": started + submitted, "started": started, "submitted": submitted}


ACTIONS = {
    "Submitted": "Assign a reviewer and review the application",
    "Under Review": "Complete the review",
    "More Information Required": "Follow up on requested information",
    "Shortlisted": "Decide on membership and placement",
    "Invited": "Check the membership invitation",
    "Onboarded": "Review team placement and contributions",
    "Waitlisted": "Revisit availability",
    "Declined": "Review closed",
}


def registration_rows(started_only=False):
    from .portal import steps
    rows = []
    for intake in in_progress().select_related("reviewer__identity"):
        if intake.identity_id:
            stage, action = "Completing checklist", "Check onboarding progress"
        elif intake.provider_id:
            stage, action = "Awaiting activation", "Follow up on the account link"
        elif intake.mail_error:
            stage, action = "Email needs attention", "Check the invitation error"
        else:
            stage, action = "Email queued", "Check invitation processing"
        personal = intake.draft.get("personal", {})
        rows.append((intake.requested, dict(name=intake.name, email=intake.email, phone=personal.get("phone",""),
            progress=f"{sum(section in intake.confirmed for section in steps(intake.draft))} of {len(steps(intake.draft))} sections complete",
            institution=personal.get("institution",""), stage=stage, action=action, reviewer=intake.reviewer,
            follow_up=intake.follow_up, intake=intake, reference=intake.reference)))
    if not started_only:
        for app in PortalApplication.objects.select_related("reviewer__identity"):
            rows.append((app.submitted, dict(name=app.full_name, email=app.email, phone=app.phone,
                institution=app.institution, stage=app.status, action=ACTIONS.get(app.status,"Open the application"),
                reviewer=app.reviewer, follow_up=app.follow_up, app=app, reference=app.reference)))
    return [row for _,row in sorted(rows,key=lambda pair:pair[0],reverse=True)]
