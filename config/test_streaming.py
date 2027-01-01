from unittest.mock import AsyncMock, patch

from django.test import TestCase, override_settings
from django.urls import reverse
from livekit import api

from config.accounts.models import Role
from config.people.models import Membership
from config.test_people import workspace


@override_settings(LIVE_ENABLED=True, LIVEKIT_API_KEY="test", LIVEKIT_API_SECRET="a" * 40,
                   LIVEKIT_URL="wss://test.invalid", PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class StreamingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.host = workspace("teacher", Role.MANAGEMENT)
        cls.viewer = workspace("student", Role.MEMBER)
        Membership.objects.get_or_create(identity=cls.viewer.identity, scope=cls.viewer.scope)

    def setUp(self):
        self.url = reverse("live-access")
        self.client.force_login(self.viewer.identity.user)

    def test_permissions(self):
        self.assertContains(self.client.get(reverse("live-watch")), 'data-mode="member"')
        self.assertEqual(self.client.get(reverse("live-studio")).status_code, 403)
        for action in ("start", "end"):
            self.assertEqual(self.client.post(self.url, {"action": action, "title": "Test"}).status_code, 403)
        Membership.objects.filter(identity=self.viewer.identity).update(status="inactive")
        self.assertEqual(self.client.post(self.url, {"action": "list"}).status_code, 403)

    @override_settings(LIVE_ENABLED=False)
    def test_disabled(self):
        self.assertEqual(self.client.get(reverse("live-watch")).status_code, 404)

    @patch("config.streaming.views.api.LiveKitAPI")
    def test_scope_publisher_and_viewer(self, service):
        rpc = AsyncMock()
        service.return_value.__aenter__.return_value.room = rpc
        rpc.list_rooms.return_value = api.ListRoomsResponse(rooms=[
            api.Room(name="dn-academy-1-active", metadata="Workshop", num_publishers=1),
            api.Room(name="dn-ecosystem-1-other", num_publishers=1),
            api.Room(name="dn-academy-1-idle", num_publishers=0),
        ])
        visible = self.client.post(self.url, {"action": "list"}).json()
        self.assertEqual(visible["sessions"], [{"id": "dn-academy-1-active", "title": "Workshop"}])
        for room in ("dn-ecosystem-1-other", "dn-academy-1-idle"):
            self.assertEqual(self.client.post(self.url, {"action": "join", "room": room}).status_code, 404)
        verifier = api.TokenVerifier("test", "a" * 40)
        data = self.client.post(self.url, {"action": "join", "room": "dn-academy-1-active"}).json()
        grants = verifier.verify(data["token"]).video
        self.assertFalse(grants.can_publish)
        self.assertFalse(grants.can_publish_data)
        self.assertTrue(grants.can_subscribe)
        self.assertEqual(grants.room, "dn-academy-1-active")
        self.client.force_login(self.host.identity.user)
        self.assertContains(self.client.get(reverse("live-studio")), 'data-mode="host"')
        data = self.client.post(self.url, {"action": "start", "title": "Lesson"}).json()
        self.assertTrue(verifier.verify(data["token"]).video.can_publish)
        self.assertEqual(self.client.post(self.url, {"action": "end", "room": "dn-academy-999-other"}).status_code, 403)
        self.assertTrue(self.client.post(self.url, {"action": "end", "room": data["room"]}).json()["ended"])
        rpc.delete_room.assert_awaited_once()

    @patch("config.streaming.views.api.LiveKitAPI")
    def test_mobile_bearer(self, service):
        rpc = AsyncMock()
        service.return_value.__aenter__.return_value.room = rpc
        rpc.list_rooms.return_value = api.ListRoomsResponse(rooms=[
            api.Room(name="dn-academy-1-active", metadata="Workshop", num_publishers=1)])
        base = "/api/mobile/v1/"
        self.assertEqual(self.client.get(base + "live").status_code, 401)
        token = self.client.post(base + "login", {
            "email": self.viewer.identity.email, "password": "unused-test-password", "platform": "android",
        }, content_type="application/json").json()["token"]
        auth = {"HTTP_AUTHORIZATION": "Bearer " + token}
        room = self.client.get(base + "live", **auth).json()["sessions"][0]["id"]
        data = self.client.get(base + "live", {"room": room}, **auth).json()
        self.assertFalse(api.TokenVerifier("test", "a" * 40).verify(data["token"]).video.can_publish)
