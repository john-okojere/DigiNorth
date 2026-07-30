from django.test import TestCase
from django.urls import reverse

from .models import JoinSubmission


class JoinSubmissionTests(TestCase):
    def test_join_saves_nigerian_contact_and_location(self):
        response = self.client.post(
            reverse("pages:join"),
            {
                "full_name": "Ada Okafor",
                "phone": "0801 234 5678",
                "email": "ada@example.com",
                "state": "Lagos",
                "city": "Ikeja",
                "tech_skill": "Frontend",
                "is_new_to_tech": "yes",
                "learning_goal": "React",
                "consent": "true",
            },
        )

        self.assertRedirects(response, reverse("pages:join"))
        submission = JoinSubmission.objects.get()
        self.assertEqual(submission.phone, "+2348012345678")
        self.assertEqual(submission.state, "Lagos")
        self.assertEqual(submission.city, "Ikeja")

    def test_join_rejects_city_outside_selected_state(self):
        response = self.client.post(
            reverse("pages:join"),
            {
                "full_name": "Ada Okafor",
                "phone": "+2348012345678",
                "email": "ada@example.com",
                "state": "Lagos",
                "city": "Kano",
                "tech_skill": "Frontend",
                "is_new_to_tech": "yes",
                "learning_goal": "React",
                "consent": "true",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(JoinSubmission.objects.exists())
        self.assertFormError(response.context["form"], "city", "Select a city in the chosen state.")
