from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.views import LoginView
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy

from .forms import (
    BlogPostForm,
    EventForm,
    EventRegistrationForm,
    GalleryImageForm,
    JoinSubmissionForm,
)
from .models import BlogPost, Event, EventRegistration, GalleryImage, JoinSubmission
from .nigeria_locations import NIGERIA_LOCATIONS


def _base_context(page_name: str):
    return {"page_name": page_name}


def _staff_check(user):
    return user.is_authenticated and user.is_staff


staff_required = user_passes_test(_staff_check)


def home(request):
    featured_events = Event.objects.filter(is_published=True).order_by("start_date")[:3]
    return render(
        request,
        "pages/home.html",
        {
            **_base_context("home"),
            "featured_events": featured_events,
        },
    )


def about(request):
    return render(request, "pages/about.html", _base_context("about"))


def gallery(request):
    gallery_items = GalleryImage.objects.filter(is_published=True)
    return render(
        request,
        "pages/gallery.html",
        {
            **_base_context("gallery"),
            "gallery_items": gallery_items,
        },
    )


def sponsor(request):
    return render(request, "pages/sponsor.html", _base_context("sponsor"))


def events(request):
    event_items = Event.objects.filter(is_published=True).order_by("-start_date")
    return render(
        request,
        "pages/events.html",
        {
            **_base_context("events"),
            "event_items": event_items,
        },
    )


def join(request):
    if request.method == "POST":
        form = JoinSubmissionForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Thanks. Your submission has been received.")
            return redirect("pages:join")
        messages.error(request, "Please complete all required fields and agree to the terms.")
    else:
        form = JoinSubmissionForm()

    return render(
        request,
        "pages/join.html",
        {
            **_base_context("join"),
            "form": form,
            "nigeria_locations": NIGERIA_LOCATIONS,
        },
    )


def event_register(request, pk):
    event = get_object_or_404(Event, pk=pk, is_published=True)
    if request.method == "POST":
        form = EventRegistrationForm(request.POST)
        if form.is_valid():
            registration = form.save(commit=False)
            registration.event = event
            registration.save()
            messages.success(request, f"Registration received for {event.title}.")
            return redirect("pages:events")
        messages.error(request, "Please complete the required event registration fields.")
    else:
        form = EventRegistrationForm()

    return render(
        request,
        "pages/event_register.html",
        {
            **_base_context("events"),
            "event": event,
            "form": form,
        },
    )


class DashboardLoginView(LoginView):
    template_name = "dashboard/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        return reverse_lazy("pages:dashboard_home")


def dashboard_logout(request):
    logout(request)
    return redirect("pages:dashboard_login")


@login_required
@staff_required
def dashboard_home(request):
    return render(
        request,
        "dashboard/home.html",
        {
            **_base_context("dashboard"),
            "section": "home",
            "events_count": Event.objects.count(),
            "gallery_count": GalleryImage.objects.count(),
            "join_count": JoinSubmission.objects.count(),
            "blog_count": BlogPost.objects.count(),
            "recent_submissions": JoinSubmission.objects.all()[:8],
        },
    )


@login_required
@staff_required
def dashboard_events(request):
    if request.method == "POST":
        form = EventForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Event created successfully.")
            return redirect("pages:dashboard_events")
    else:
        form = EventForm()

    return render(
        request,
        "dashboard/events.html",
        {
            **_base_context("dashboard"),
            "section": "events",
            "form": form,
            "items": Event.objects.all(),
        },
    )


@login_required
@staff_required
def dashboard_event_edit(request, pk):
    item = get_object_or_404(Event, pk=pk)
    if request.method == "POST":
        form = EventForm(request.POST, request.FILES, instance=item)
        if form.is_valid():
            form.save()
            messages.success(request, "Event updated.")
            return redirect("pages:dashboard_events")
    else:
        form = EventForm(instance=item)

    return render(
        request,
        "dashboard/events.html",
        {
            **_base_context("dashboard"),
            "section": "events",
            "form": form,
            "items": Event.objects.all(),
            "editing": item,
        },
    )


@login_required
@staff_required
def dashboard_event_delete(request, pk):
    item = get_object_or_404(Event, pk=pk)
    item.delete()
    messages.success(request, "Event deleted.")
    return redirect("pages:dashboard_events")


@login_required
@staff_required
def dashboard_gallery(request):
    if request.method == "POST":
        form = GalleryImageForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Gallery item created successfully.")
            return redirect("pages:dashboard_gallery")
    else:
        form = GalleryImageForm()

    return render(
        request,
        "dashboard/gallery.html",
        {
            **_base_context("dashboard"),
            "section": "gallery",
            "form": form,
            "items": GalleryImage.objects.all(),
        },
    )


@login_required
@staff_required
def dashboard_gallery_edit(request, pk):
    item = get_object_or_404(GalleryImage, pk=pk)
    if request.method == "POST":
        form = GalleryImageForm(request.POST, request.FILES, instance=item)
        if form.is_valid():
            form.save()
            messages.success(request, "Gallery item updated.")
            return redirect("pages:dashboard_gallery")
    else:
        form = GalleryImageForm(instance=item)

    return render(
        request,
        "dashboard/gallery.html",
        {
            **_base_context("dashboard"),
            "section": "gallery",
            "form": form,
            "items": GalleryImage.objects.all(),
            "editing": item,
        },
    )


@login_required
@staff_required
def dashboard_gallery_delete(request, pk):
    item = get_object_or_404(GalleryImage, pk=pk)
    item.delete()
    messages.success(request, "Gallery item deleted.")
    return redirect("pages:dashboard_gallery")


@login_required
@staff_required
def dashboard_blog(request):
    if request.method == "POST":
        form = BlogPostForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Blog post created successfully.")
            return redirect("pages:dashboard_blog")
    else:
        form = BlogPostForm()

    return render(
        request,
        "dashboard/blog.html",
        {
            **_base_context("dashboard"),
            "section": "blog",
            "form": form,
            "items": BlogPost.objects.all(),
        },
    )


@login_required
@staff_required
def dashboard_blog_edit(request, pk):
    item = get_object_or_404(BlogPost, pk=pk)
    if request.method == "POST":
        form = BlogPostForm(request.POST, request.FILES, instance=item)
        if form.is_valid():
            form.save()
            messages.success(request, "Blog post updated.")
            return redirect("pages:dashboard_blog")
    else:
        form = BlogPostForm(instance=item)

    return render(
        request,
        "dashboard/blog.html",
        {
            **_base_context("dashboard"),
            "section": "blog",
            "form": form,
            "items": BlogPost.objects.all(),
            "editing": item,
        },
    )


@login_required
@staff_required
def dashboard_blog_delete(request, pk):
    item = get_object_or_404(BlogPost, pk=pk)
    item.delete()
    messages.success(request, "Blog post deleted.")
    return redirect("pages:dashboard_blog")


@login_required
@staff_required
def dashboard_submissions(request):
    return render(
        request,
        "dashboard/submissions.html",
        {
            **_base_context("dashboard"),
            "section": "submissions",
            "items": JoinSubmission.objects.all(),
            "event_registrations": EventRegistration.objects.select_related("event"),
        },
    )
