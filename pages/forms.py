from django import forms
from django.utils import timezone

from .models import (
    BlogPost,
    Enquiry,
    Event,
    EventRegistration,
    GalleryImage,
    JoinSubmission,
    LeadershipMember,
    Project,
    ProjectUpdate,
    Programme,
    Cohort,
    Milestone,
)
from .nigeria_locations import NIGERIA_LOCATIONS


def normalize_nigerian_phone(value, *, required=True):
    phone = (value or "").strip().replace(" ", "").replace("-", "")
    if not phone and not required:
        return ""
    if phone.startswith("0"):
        phone = f"+234{phone[1:]}"
    elif phone.startswith("234"):
        phone = f"+{phone}"
    if not phone.startswith("+234") or not phone[1:].isdigit() or len(phone) != 14:
        raise forms.ValidationError("Enter a valid Nigerian phone number.")
    return phone


class HoneypotMixin:
    website = forms.CharField(required=False, widget=forms.HiddenInput, label="Leave this field empty")

    def clean_website(self):
        if self.cleaned_data.get("website"):
            raise forms.ValidationError("Unable to process this submission.")
        return ""


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = [
            "title", "summary", "description", "event_type", "start_date", "end_date",
            "display_date_label", "date_is_tba", "registration_opens_at", "registration_closes_at",
            "location", "city", "state", "format", "capacity", "allow_waitlist",
            "registration_url", "cover_image", "cover_image_url", "image_alt", "status",
            "is_published", "is_featured",
        ]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "registration_opens_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "registration_closes_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "summary": forms.Textarea(attrs={"rows": 3}),
            "description": forms.Textarea(attrs={"rows": 6}),
        }

    def clean(self):
        data = super().clean()
        if not data.get("start_date") and not data.get("display_date_label"):
            self.add_error("display_date_label", "Provide an exact date or a truthful display-date label.")
        if data.get("end_date") and data.get("start_date") and data["end_date"] < data["start_date"]:
            self.add_error("end_date", "End date cannot be before the start date.")
        if data.get("registration_closes_at") and data.get("registration_opens_at") and data["registration_closes_at"] < data["registration_opens_at"]:
            self.add_error("registration_closes_at", "Registration cannot close before it opens.")
        return data


class GalleryImageForm(forms.ModelForm):
    class Meta:
        model = GalleryImage
        fields = ["title", "image", "image_url", "image_alt", "caption", "category", "event", "is_published", "sort_order"]

    def clean(self):
        data = super().clean()
        if not data.get("image") and not data.get("image_url"):
            raise forms.ValidationError("Provide either an image upload or an image URL.")
        if not data.get("image_alt"):
            self.add_error("image_alt", "Describe the image for people using assistive technology.")
        return data


class BlogPostForm(forms.ModelForm):
    class Meta:
        model = BlogPost
        fields = ["title", "excerpt", "body", "category", "tags", "cover_image", "cover_image_url", "image_alt", "status", "is_published", "is_featured", "published_at", "seo_title", "meta_description"]
        widgets = {
            "excerpt": forms.Textarea(attrs={"rows": 3}),
            "body": forms.Textarea(attrs={"rows": 10}),
            "published_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }


class JoinSubmissionForm(HoneypotMixin, forms.ModelForm):
    website = forms.CharField(required=False, widget=forms.HiddenInput, label="Leave this field empty")
    consent = forms.BooleanField(required=True, label="I agree to the privacy notice")

    class Meta:
        model = JoinSubmission
        fields = ["full_name", "phone", "email", "state", "city", "tech_skill", "is_new_to_tech", "learning_goal", "consent"]
        widgets = {
            "learning_goal": forms.Textarea(attrs={"rows": 4}),
            "state": forms.Select(),
            "city": forms.Select(),
        }

    def clean_phone(self):
        return normalize_nigerian_phone(self.cleaned_data["phone"])

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if JoinSubmission.objects.filter(email__iexact=email, status__in=["new", "reviewing", "accepted"]).exists():
            raise forms.ValidationError("An active community application already exists for this email address.")
        return email

    def clean(self):
        data = super().clean()
        state, city = data.get("state"), data.get("city")
        if state not in NIGERIA_LOCATIONS:
            self.add_error("state", "Select a valid Nigerian state.")
        elif city not in NIGERIA_LOCATIONS[state]:
            self.add_error("city", "Select a city in the chosen state.")
        return data


class EventRegistrationForm(HoneypotMixin, forms.ModelForm):
    website = forms.CharField(required=False, widget=forms.HiddenInput, label="Leave this field empty")
    privacy_consent = forms.BooleanField(required=True, label="I agree to the privacy notice")

    class Meta:
        model = EventRegistration
        fields = ["full_name", "email", "phone", "note", "privacy_consent"]
        widgets = {"note": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, event=None, **kwargs):
        self.event = event
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if self.event and EventRegistration.objects.filter(event=self.event, email__iexact=email).exclude(status="cancelled").exists():
            raise forms.ValidationError("This email is already registered for the event.")
        return email

    def clean_phone(self):
        phone = normalize_nigerian_phone(self.cleaned_data.get("phone"), required=False)
        if phone and self.event and EventRegistration.objects.filter(event=self.event, phone=phone).exclude(status="cancelled").exists():
            raise forms.ValidationError("This phone number is already registered for the event.")
        return phone

    def save(self, commit=True):
        registration = super().save(commit=False)
        registration.event = self.event
        if self.event.capacity and self.event.registrations.filter(status="registered").count() >= self.event.capacity:
            registration.status = "waitlist"
        if commit:
            registration.save()
        return registration


class EnquiryForm(HoneypotMixin, forms.ModelForm):
    website = forms.CharField(required=False, widget=forms.HiddenInput, label="Leave this field empty")
    consent = forms.BooleanField(required=True, label="I agree to the privacy notice")

    class Meta:
        model = Enquiry
        fields = ["full_name", "organisation", "email", "phone", "message", "consent"]
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}

    def __init__(self, *args, enquiry_type=None, **kwargs):
        self.enquiry_type = enquiry_type
        super().__init__(*args, **kwargs)

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean_phone(self):
        return normalize_nigerian_phone(self.cleaned_data.get("phone"), required=False)

    def clean(self):
        data = super().clean()
        if self.enquiry_type and Enquiry.objects.filter(enquiry_type=self.enquiry_type, email__iexact=data.get("email", ""), status__in=["new", "reviewing"]).exists():
            raise forms.ValidationError("We already have an active enquiry from this email address.")
        return data

    def save(self, commit=True):
        enquiry = super().save(commit=False)
        enquiry.enquiry_type = self.enquiry_type
        if commit:
            enquiry.save()
        return enquiry


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        exclude = ("slug", "created_at", "updated_at")
        widgets = {"summary": forms.Textarea(attrs={"rows": 3}), "problem_statement": forms.Textarea(attrs={"rows": 5}), "proposed_solution": forms.Textarea(attrs={"rows": 5}), "why_it_matters": forms.Textarea(attrs={"rows": 4}), "contribution_details": forms.Textarea(attrs={"rows": 4})}


class LeadershipMemberForm(forms.ModelForm):
    class Meta:
        model = LeadershipMember
        exclude = ("slug", "created_at", "updated_at")
        widgets = {
            "short_bio": forms.Textarea(attrs={"rows": 3}),
            "full_bio": forms.Textarea(attrs={"rows": 6}),
        }


class ProjectUpdateForm(forms.ModelForm):
    class Meta:
        model = ProjectUpdate
        fields = ["title", "summary", "work_completed", "learning", "blocker", "next_step", "category", "project", "programme", "cohort", "milestone", "external_url", "evidence_image", "image_alt"]
        widgets = {name: forms.Textarea(attrs={"rows": 4}) for name in ("summary", "work_completed", "learning", "blocker", "next_step")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["project"].queryset = Project.objects.filter(is_published=True, is_archived=False)
        self.fields["programme"].queryset = Programme.objects.filter(is_published=True)
        self.fields["cohort"].queryset = Cohort.objects.filter(is_published=True)
        self.fields["milestone"].queryset = Milestone.objects.filter(is_public=True, project__is_published=True, project__is_archived=False)

    def save(self, commit=True, author=None):
        update = super().save(commit=False)
        update.author = author
        update.status = "submitted"
        update.submitted_at = timezone.now()
        if commit:
            update.save()
        return update
