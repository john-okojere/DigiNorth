from django import forms

from .models import BlogPost, Event, EventRegistration, GalleryImage, JoinSubmission


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = [
            "title",
            "summary",
            "start_date",
            "end_date",
            "location",
            "registration_url",
            "cover_image",
            "cover_image_url",
            "is_published",
            "is_featured",
        ]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "summary": forms.Textarea(attrs={"rows": 4}),
        }


class GalleryImageForm(forms.ModelForm):
    class Meta:
        model = GalleryImage
        fields = [
            "title",
            "image",
            "image_url",
            "category",
            "event",
            "is_published",
            "sort_order",
        ]

    def clean(self):
        cleaned_data = super().clean()
        image = cleaned_data.get("image")
        image_url = cleaned_data.get("image_url")

        if not image and not image_url:
            raise forms.ValidationError("Provide either an image upload or an image URL.")

        return cleaned_data


class BlogPostForm(forms.ModelForm):
    class Meta:
        model = BlogPost
        fields = [
            "title",
            "excerpt",
            "body",
            "cover_image",
            "cover_image_url",
            "is_published",
            "published_at",
        ]
        widgets = {
            "excerpt": forms.Textarea(attrs={"rows": 3}),
            "body": forms.Textarea(attrs={"rows": 8}),
            "published_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }


class JoinSubmissionForm(forms.ModelForm):
    class Meta:
        model = JoinSubmission
        fields = ["full_name", "email", "tech_skill", "is_new_to_tech", "learning_goal", "consent"]
        widgets = {
            "learning_goal": forms.Textarea(attrs={"rows": 4}),
        }


class EventRegistrationForm(forms.ModelForm):
    class Meta:
        model = EventRegistration
        fields = ["full_name", "email", "phone", "note"]
        widgets = {
            "note": forms.Textarea(attrs={"rows": 3}),
        }
