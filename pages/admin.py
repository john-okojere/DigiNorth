from django.contrib import admin

from .models import BlogPost, Event, EventRegistration, GalleryImage, JoinSubmission


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "start_date",
        "end_date",
        "location",
        "is_published",
        "is_featured",
    )
    list_filter = ("is_published", "is_featured", "start_date")
    search_fields = ("title", "location", "summary")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(GalleryImage)
class GalleryImageAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "event", "is_published", "sort_order")
    list_filter = ("category", "is_published")
    search_fields = ("title",)


@admin.register(JoinSubmission)
class JoinSubmissionAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone", "email", "state", "city", "tech_skill", "is_new_to_tech", "consent", "created_at")
    list_filter = ("state", "is_new_to_tech", "consent", "created_at")
    search_fields = ("full_name", "phone", "email", "state", "city", "tech_skill", "learning_goal")


@admin.register(EventRegistration)
class EventRegistrationAdmin(admin.ModelAdmin):
    list_display = ("event", "full_name", "email", "phone", "created_at")
    list_filter = ("event", "created_at")
    search_fields = ("event__title", "full_name", "email", "phone")


@admin.register(BlogPost)
class BlogPostAdmin(admin.ModelAdmin):
    list_display = ("title", "is_published", "published_at", "created_at")
    list_filter = ("is_published", "published_at")
    search_fields = ("title", "excerpt", "body")
    prepopulated_fields = {"slug": ("title",)}
