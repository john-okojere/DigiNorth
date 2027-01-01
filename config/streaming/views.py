"""Django controls admission. Media travels directly between browsers and LiveKit."""
from datetime import timedelta
from uuid import uuid4

from aiohttp import ClientTimeout, ClientError
from asgiref.sync import async_to_sync
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from livekit import api

from config.accounts.models import Role
from config.dashboard.layout import workspace_context


def current(request, studio):
    if not settings.LIVE_ENABLED:
        raise Http404
    context = workspace_context(request)
    ws = context and context["workspace"]
    if not ws or ws.identity.development_only or ws.role != (Role.MANAGEMENT if studio else Role.MEMBER):
        raise PermissionDenied
    return ws, context["name"]


@login_required
@never_cache
def page(request, studio=False):
    ws, name = current(request, studio)
    return render(request, "live/room.html", {"studio": studio, "name": name, "scope": ws.get_scope_display()})


def ticket(ws, name, room, host):
    identity = f"teacher-{ws.pk}" if host else f"viewer-{ws.pk}-{uuid4().hex[:10]}"
    grants = api.VideoGrants(room_join=True, room=room, can_publish=host,
                             can_publish_data=False, can_subscribe=not host)
    token = (api.AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
             .with_identity(identity).with_name(name).with_ttl(timedelta(minutes=2))
             .with_grants(grants).to_jwt())
    return {"url": settings.LIVEKIT_URL, "token": token, "room": room}


async def control(ws, name, action, room, title):
    prefix = f"dn-{ws.scope}-"
    owner = f"{prefix}{ws.pk}-"
    async with api.LiveKitAPI(settings.LIVEKIT_API_URL, settings.LIVEKIT_API_KEY,
                              settings.LIVEKIT_API_SECRET, timeout=ClientTimeout(total=6)) as client:
        if action == "start":
            room = owner + uuid4().hex
            await client.room.create_room(api.CreateRoomRequest(
                name=room, metadata=title, empty_timeout=90, departure_timeout=15))
            return ticket(ws, name, room, True)
        if action == "end":
            if not room.startswith(owner):
                raise PermissionDenied
            await client.room.delete_room(api.DeleteRoomRequest(room=room))
            return {"ended": True}
        response = await client.room.list_rooms(api.ListRoomsRequest(names=[room] if room else []))
        visible = [{"id": r.name, "title": r.metadata} for r in response.rooms
                   if r.name.startswith(prefix) and r.num_publishers > 0]
        if action == "list":
            return {"sessions": visible}
        if not any(r["id"] == room for r in visible):
            raise Http404
        return ticket(ws, name, room, False)


@login_required
@require_POST
@never_cache
def access(request):
    action = request.POST.get("action")
    title = request.POST.get("title", "").strip()
    room = request.POST.get("room", "")
    if action not in ("start", "list", "join", "end") or len(room) > 128 or (
            action == "start" and not 1 <= len(title) <= 100):
        return JsonResponse({"error": "Check the session details."}, status=400)
    ws, name = current(request, action in ("start", "end"))
    try:
        return JsonResponse(async_to_sync(control)(ws, name, action, room, title))
    except (ClientError, TimeoutError, api.TwirpError):
        return JsonResponse({"error": "Live service unavailable. Please retry."}, status=503)


def viewer_access(ws, name, room):
    from config.mobile.api import Problem
    if not settings.LIVE_ENABLED or len(room) > 128:
        raise Http404
    try:
        return async_to_sync(control)(ws, name, "join" if room else "list", room, "")
    except (ClientError, TimeoutError, api.TwirpError) as exc:
        raise Problem(503, "Live service unavailable. Please retry.") from exc
