from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .forms import EventRegistrationForm, GalleryImageForm
from .models import (
    BlogPost,
    Enquiry,
    Event,
    EventSection,
    EventRegistration,
    JoinSubmission,
    LeadershipMember,
    Project,
    ProjectUpdate,
)


class PublicPageTests(TestCase):
    def test_core_public_pages_render(self):
        names = [
            "home", "ecosystem", "community", "academy", "buildlab", "projects",
            "updates", "events", "stories", "gallery", "about", "leadership", "join", "privacy",
        ]
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(f"pages:{name}")).status_code, 200)

    def test_footer_branding_year_and_no_anonymous_dashboard_link(self):
        response = self.client.get(reverse("pages:home"))
        self.assertContains(response, "DigiNorth is powered by <strong>Digi02 Tech Systems</strong> and <strong>Nethawk Solutions Limited</strong>.", html=True)
        self.assertContains(response, str(timezone.localdate().year))
        self.assertNotContains(response, "Open Dashboard")
        self.assertNotContains(response, 'href="#"')

    def test_public_motion_assets_and_accessible_controls_are_present(self):
        response = self.client.get(reverse("pages:home"))
        self.assertContains(response, "css/motion.css")
        self.assertContains(response, 'js/motion.js" defer')
        self.assertContains(response, 'data-scroll-progress')
        self.assertContains(response, 'data-scroll-top aria-label="Scroll to top"')
        with open("static/css/motion.css", encoding="utf-8") as stylesheet:
            css = stylesheet.read()
        self.assertIn("prefers-reduced-motion:reduce", css)
        self.assertIn("--motion-duration-base", css)
        with open("static/js/motion.js", encoding="utf-8") as script:
            source = script.read()
        self.assertIn("IntersectionObserver", source)
        self.assertNotIn("gsap", source.lower())

    def test_sponsor_uses_dedicated_workflow(self):
        response = self.client.get(reverse("pages:sponsor"))
        self.assertRedirects(response, reverse("pages:enquiry", kwargs={"enquiry_type": "sponsor"}), status_code=301)
        response = self.client.post(
            reverse("pages:enquiry", kwargs={"enquiry_type": "sponsor"}),
            {"full_name": "Partner Contact", "organisation": "Example Org", "email": "partner@example.com", "phone": "08012345678", "message": "We would like to discuss support.", "consent": "on"},
        )
        self.assertRedirects(response, reverse("pages:enquiry", kwargs={"enquiry_type": "sponsor"}))
        self.assertEqual(Enquiry.objects.get().enquiry_type, "sponsor")

    def test_robots_and_sitemap(self):
        self.assertContains(self.client.get(reverse("pages:robots")), "Disallow: /dashboard/")
        self.assertContains(self.client.get(reverse("pages:sitemap")), "<urlset", status_code=200)


class JoinSubmissionTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_join_saves_nigerian_contact_and_location(self):
        response = self.client.post(reverse("pages:join"), {"full_name": "Ada Okafor", "phone": "0801 234 5678", "email": "ada@example.com", "state": "Lagos", "city": "Ikeja", "tech_skill": "Frontend", "is_new_to_tech": "yes", "learning_goal": "React", "consent": "true"})
        self.assertRedirects(response, reverse("pages:join"))
        self.assertEqual(JoinSubmission.objects.get().phone, "+2348012345678")

    def test_join_rejects_city_outside_selected_state(self):
        response = self.client.post(reverse("pages:join"), {"full_name": "Ada Okafor", "phone": "+2348012345678", "email": "ada@example.com", "state": "Lagos", "city": "Kano", "tech_skill": "Frontend", "is_new_to_tech": "yes", "learning_goal": "React", "consent": "true"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(JoinSubmission.objects.exists())
        self.assertFormError(response.context["form"], "city", "Select a city in the chosen state.")

    def test_duplicate_active_application_is_rejected(self):
        JoinSubmission.objects.create(full_name="Ada", phone="+2348012345678", email="ada@example.com", state="Lagos", city="Ikeja", consent=True)
        response = self.client.post(reverse("pages:join"), {"full_name": "Ada Again", "phone": "08012345679", "email": "ADA@example.com", "state": "Lagos", "city": "Ikeja", "tech_skill": "Data", "is_new_to_tech": "no", "learning_goal": "Build", "consent": "true"})
        self.assertEqual(JoinSubmission.objects.count(), 1)
        self.assertFormError(response.context["form"], "email", "An active community application already exists for this email address.")

    def test_honeypot_rejects_bot_submission(self):
        response = self.client.post(reverse("pages:join"), {"full_name": "Bot", "phone": "08012345678", "email": "bot@example.com", "state": "Lagos", "city": "Ikeja", "tech_skill": "Spam", "is_new_to_tech": "no", "learning_goal": "Spam", "consent": "true", "website": "https://spam.example"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(JoinSubmission.objects.exists())

    def test_public_form_is_rate_limited(self):
        for _ in range(6):
            self.assertEqual(self.client.post(reverse("pages:join"), {}).status_code, 200)
        self.assertEqual(self.client.post(reverse("pages:join"), {}).status_code, 429)


class SlugAndPublicationTests(TestCase):
    def test_duplicate_and_empty_slugs_are_safe(self):
        first = Project.objects.create(title="Same title", summary="One", problem_statement="Problem")
        second = Project.objects.create(title="Same title", summary="Two", problem_statement="Problem")
        third = Project.objects.create(title="!!!", summary="Three", problem_statement="Problem")
        fourth = Project.objects.create(title="!!!", summary="Four", problem_statement="Problem")
        unicode_project = Project.objects.create(title="Arewa Ƙirƙira", summary="Five", problem_statement="Problem")
        self.assertEqual((first.slug, second.slug), ("same-title", "same-title-2"))
        self.assertEqual((third.slug, fourth.slug), ("untitled", "untitled-2"))
        self.assertTrue(unicode_project.slug)

    def test_manual_slug_is_stable(self):
        project = Project.objects.create(title="Project", slug="chosen-slug", summary="Summary", problem_statement="Problem")
        project.title = "Renamed"; project.save(); project.refresh_from_db()
        self.assertEqual(project.slug, "chosen-slug")

    def test_only_public_projects_and_updates_are_visible(self):
        public = Project.objects.create(title="Public project", summary="Visible summary", problem_statement="Problem", is_published=True)
        Project.objects.create(title="Draft project", summary="Private summary", problem_statement="Problem", is_published=False)
        ProjectUpdate.objects.create(title="Published update", summary="Visible update", project=public, status="published", published_at=timezone.now())
        ProjectUpdate.objects.create(title="Submitted update", summary="Private update", project=public, status="submitted")
        project_page = self.client.get(reverse("pages:projects"))
        update_page = self.client.get(reverse("pages:updates"))
        self.assertContains(project_page, "Public project"); self.assertNotContains(project_page, "Draft project")
        self.assertContains(update_page, "Published update"); self.assertNotContains(update_page, "Submitted update")

    def test_draft_and_scheduled_stories_are_private(self):
        BlogPost.objects.create(title="Public story", body="Public body", status="published", is_published=True, published_at=timezone.now() - timedelta(hours=1))
        BlogPost.objects.create(title="Draft story", body="Draft body", status="draft", is_published=False)
        BlogPost.objects.create(title="Future story", body="Future body", status="published", is_published=True, published_at=timezone.now() + timedelta(days=1))
        response = self.client.get(reverse("pages:stories"))
        self.assertContains(response, "Public story"); self.assertNotContains(response, "Draft story"); self.assertNotContains(response, "Future story")


class EventTests(TestCase):
    def setUp(self):
        cache.clear()
        self.event = Event.objects.create(title="Known-month event", summary="Summary", display_date_label="October 2026", date_is_tba=True, status="published", is_published=True, capacity=1, allow_waitlist=True)

    def payload(self, email="person@example.com", phone="08012345678"):
        return {"full_name": "Test Person", "email": email, "phone": phone, "note": "", "privacy_consent": "on"}

    def test_month_only_date_is_displayed_without_invented_day(self):
        response = self.client.get(reverse("pages:event_detail", kwargs={"slug": self.event.slug}))
        self.assertContains(response, "October 2026")
        self.assertNotContains(response, "1 October 2026")

    def test_only_published_event_sections_render(self):
        EventSection.objects.create(event=self.event, section_type="tracks", heading="Confirmed tracks", body="Approved programme", is_published=True)
        EventSection.objects.create(event=self.event, section_type="prizes", heading="Draft prizes", body="Unconfirmed information", is_published=False)
        response = self.client.get(reverse("pages:event_detail", kwargs={"slug": self.event.slug}))
        self.assertContains(response, "Confirmed tracks")
        self.assertNotContains(response, "Draft prizes")

    def test_registration_duplicate_and_waitlist(self):
        first = EventRegistrationForm(self.payload(), event=self.event)
        self.assertTrue(first.is_valid(), first.errors); first.save()
        duplicate = EventRegistrationForm(self.payload(email="PERSON@example.com", phone="08099999999"), event=self.event)
        self.assertFalse(duplicate.is_valid())
        second = EventRegistrationForm(self.payload(email="second@example.com", phone="08022222222"), event=self.event)
        self.assertTrue(second.is_valid(), second.errors)
        registration = second.save()
        self.assertEqual(registration.status, "waitlist")

    def test_registration_success_has_reference(self):
        response = self.client.post(reverse("pages:event_register", kwargs={"slug": self.event.slug}), self.payload())
        self.assertEqual(response.status_code, 302)
        response = self.client.get(reverse("pages:event_registration_success", kwargs={"slug": self.event.slug}))
        self.assertContains(response, EventRegistration.objects.get().reference)

    def test_capacity_without_waitlist_closes_registration(self):
        form = EventRegistrationForm(self.payload(), event=self.event)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.event.allow_waitlist = False
        self.event.save(update_fields=["allow_waitlist"])
        response = self.client.post(
            reverse("pages:event_register", kwargs={"slug": self.event.slug}),
            self.payload(email="second@example.com", phone="08022222222"),
        )
        self.assertRedirects(response, reverse("pages:event_detail", kwargs={"slug": self.event.slug}))
        self.assertEqual(EventRegistration.objects.count(), 1)


class DashboardSecurityTests(TestCase):
    def setUp(self):
        self.event = Event.objects.create(title="Event to archive", summary="Summary", start_date=date(2026, 10, 1))
        User = get_user_model()
        self.nonstaff = User.objects.create_user("member", password="safe-test-password")
        self.staff = User.objects.create_user("staff", password="safe-test-password", is_staff=True)
        self.superuser = User.objects.create_superuser("admin", "admin@example.com", "safe-test-password")

    def test_dashboard_access_boundaries(self):
        url = reverse("pages:dashboard_home")
        self.assertRedirects(self.client.get(url), f"{reverse('pages:dashboard_login')}?next={url}")
        self.client.force_login(self.nonstaff)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, f"{reverse('pages:dashboard_login')}?next={url}")
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_get_cannot_delete_and_unpermitted_staff_cannot_post(self):
        url = reverse("pages:dashboard_event_delete", kwargs={"pk": self.event.pk})
        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.event.refresh_from_db(); self.assertNotEqual(self.event.status, "archived")
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.event.refresh_from_db(); self.assertNotEqual(self.event.status, "archived")

    def test_authorised_post_archives_instead_of_deleting(self):
        self.client.force_login(self.superuser)
        response = self.client.post(reverse("pages:dashboard_event_delete", kwargs={"pk": self.event.pk}))
        self.assertRedirects(response, reverse("pages:dashboard_events"))
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "archived")
        self.assertFalse(self.event.is_published)

    def test_delete_post_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.superuser)
        response = client.post(reverse("pages:dashboard_event_delete", kwargs={"pk": self.event.pk}))
        self.assertEqual(response.status_code, 403)
        self.event.refresh_from_db(); self.assertNotEqual(self.event.status, "archived")

    def test_staff_route_enforces_model_permission(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("pages:dashboard_events")).status_code, 403)
        self.staff.user_permissions.add(Permission.objects.get(codename="view_event"))
        self.assertEqual(self.client.get(reverse("pages:dashboard_events")).status_code, 200)


class LeadershipTests(TestCase):
    def setUp(self):
        cache.clear()
        self.john = LeadershipMember.objects.create(full_name="John Okojere", role="Ecosystem Lead", ecosystem_area="Ecosystem strategy", portrait_static_path="images/optimized/leadership-john.webp", portrait_alt_text="John Okojere, Ecosystem Lead", display_order=1, is_featured=True, is_published=True)
        self.abraham = LeadershipMember.objects.create(full_name="Abraham Salifu", role="Community Lead", ecosystem_area="Community building", display_order=2, is_featured=True, is_published=True)
        LeadershipMember.objects.create(full_name="Private Person", role="Private", ecosystem_area="Internal", is_featured=True, is_published=False)

    def test_public_leadership_only_shows_published_profiles(self):
        response = self.client.get(reverse("pages:leadership"))
        self.assertContains(response, "John Okojere")
        self.assertContains(response, "Abraham Salifu")
        self.assertNotContains(response, "Private Person")
        self.assertContains(response, "John Okojere, Ecosystem Lead")

    def test_home_uses_local_optimized_image_and_lazy_below_fold_images(self):
        response = self.client.get(reverse("pages:home"))
        self.assertContains(response, "optimized/community-hero.webp")
        self.assertContains(response, 'fetchpriority="high"')
        self.assertContains(response, 'loading="lazy"')
        self.assertContains(response, "leadership-john.webp")
        self.assertContains(response, "AS")


class UploadValidationTests(TestCase):
    def test_executable_and_malformed_images_are_rejected(self):
        executable = GalleryImageForm(
            {"title": "Unsafe", "image_alt": "Unsafe upload", "category": "all", "sort_order": 0},
            {"image": SimpleUploadedFile("payload.php", b"<?php echo 'unsafe'; ?>")},
        )
        malformed = GalleryImageForm(
            {"title": "Broken", "image_alt": "Broken upload", "category": "all", "sort_order": 0},
            {"image": SimpleUploadedFile("broken.png", b"not an image", content_type="image/png")},
        )
        self.assertFalse(executable.is_valid())
        self.assertFalse(malformed.is_valid())
