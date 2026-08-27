from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from pages.models import Event, ProjectUpdate

from .models import DailyClockIn


def _hub_timezone():
    return ZoneInfo(getattr(settings, "HUB_TIME_ZONE", "Africa/Lagos"))


def _hub_local_now():
    return timezone.now().astimezone(_hub_timezone())


def _member_identity(user):
    full_name = user.get_full_name().strip()
    member_name = full_name or user.get_username() or user.email or "Member"
    first_name = user.first_name.strip() or member_name.split()[0]
    parts = [part for part in member_name.split() if part]
    initials = "".join(part[0].upper() for part in parts[:2]) or "DN"
    return member_name, first_name, initials


def _greeting_for(hour):
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


@login_required
def home(request):
    local_now = _hub_local_now()
    now = timezone.now()
    today = local_now.date()
    member_name, first_name, member_initials = _member_identity(request.user)

    clock_in = DailyClockIn.objects.filter(user=request.user, date=today).first()
    clocked_in_local = (
        clock_in.clocked_in_at.astimezone(_hub_timezone()) if clock_in else None
    )

    current_update = (
        ProjectUpdate.objects.filter(
            author=request.user,
            status="published",
            published_at__lte=now,
            project__isnull=False,
        )
        .select_related("project", "programme", "cohort", "milestone")
        .first()
    )
    current_project = current_update.project if current_update else None

    next_event = (
        Event.objects.filter(
            is_published=True,
            status="published",
            start_date__gte=today,
        )
        .order_by("start_date", "title")
        .first()
    )

    feed_updates = (
        ProjectUpdate.objects.filter(status="published", published_at__lte=now)
        .select_related("project", "programme", "cohort", "milestone", "author")
        .order_by("-published_at", "-created_at")[:8]
    )

    return render(
        request,
        "hub/home.html",
        {
            "member_name": member_name,
            "first_name": first_name,
            "member_initials": member_initials,
            "greeting": _greeting_for(local_now.hour),
            "today_label": local_now.strftime("%A, %d %B"),
            "clock_in": clock_in,
            "clock_in_time": clocked_in_local.strftime("%H:%M") if clocked_in_local else "",
            "current_update": current_update,
            "current_project": current_project,
            "next_event": next_event,
            "feed_updates": feed_updates,
        },
    )


@login_required
@require_POST
def clock_in(request):
    local_now = _hub_local_now()
    today = local_now.date()
    now = timezone.now()

    try:
        with transaction.atomic():
            record, created = DailyClockIn.objects.get_or_create(
                user=request.user,
                date=today,
                defaults={"clocked_in_at": now, "source": "web"},
            )
    except IntegrityError:
        # The unique constraint is authoritative if two requests race.
        record = DailyClockIn.objects.get(user=request.user, date=today)
        created = False

    local_clock = record.clocked_in_at.astimezone(_hub_timezone())

    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse(
            {
                "ok": True,
                "created": created,
                "time": local_clock.strftime("%H:%M"),
                "date": local_clock.strftime("%A, %d %B"),
            }
        )

    return redirect("hub:home")


@login_required
@require_POST
def hub_logout(request):
    logout(request)
    return redirect("pages:home")
