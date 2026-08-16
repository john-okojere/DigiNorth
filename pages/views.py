from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.views import LoginView
from django.contrib.admin.views.decorators import staff_member_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Q
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    BlogPostForm,
    EnquiryForm,
    EventForm,
    EventRegistrationForm,
    GalleryImageForm,
    JoinSubmissionForm,
    LeadershipMemberForm,
    ProjectForm,
    ProjectUpdateForm,
)
from .models import (
    BlogPost,
    Cohort,
    Discipline,
    Enquiry,
    Event,
    EventRegistration,
    GalleryImage,
    JoinSubmission,
    LeadershipMember,
    Programme,
    Project,
    ProjectUpdate,
    SiteMetric,
)
from .nigeria_locations import NIGERIA_LOCATIONS


def _base_context(page_name, **extra):
    return {"page_name": page_name, **extra}


def _public_events():
    return Event.objects.filter(is_published=True, status="published")


def _public_stories():
    return BlogPost.objects.filter(
        is_published=True, status="published", published_at__lte=timezone.now()
    ).select_related("author")


def _public_projects():
    return Project.objects.filter(is_published=True, is_archived=False).select_related(
        "programme", "cohort"
    )


def _public_leaders():
    return LeadershipMember.objects.filter(is_published=True, is_archived=False)


def _rate_limited(request, scope, limit=6, period=600):
    # REMOTE_ADDR is intentionally used instead of an untrusted client-supplied
    # forwarding header. The deployment proxy should preserve the real peer IP.
    address = request.META.get("REMOTE_ADDR", "unknown")
    key = f"form-rate:{scope}:{address}"
    try:
        count = cache.get(key, 0) + 1
        cache.set(key, count, period)
        return count > limit
    except Exception:
        return False


def home(request):
    events = _public_events().filter(Q(start_date__gte=timezone.localdate()) | Q(start_date__isnull=True))[:3]
    return render(
        request,
        "pages/home.html",
        _base_context(
            "home",
            metrics=SiteMetric.objects.filter(is_published=True)[:6],
            featured_projects=_public_projects().filter(is_featured=True)[:3],
            recent_updates=ProjectUpdate.objects.filter(status="published", published_at__lte=timezone.now()).select_related("project")[:3],
            featured_events=events,
            latest_stories=_public_stories()[:3],
            featured_leaders=_public_leaders().filter(is_featured=True)[:5],
        ),
    )


def ecosystem(request):
    return render(request, "pages/ecosystem.html", _base_context("ecosystem", metrics=SiteMetric.objects.filter(is_published=True), programmes=Programme.objects.filter(is_published=True).prefetch_related("cohorts")))


def community(request):
    return render(request, "pages/community.html", _base_context("community", disciplines=Discipline.objects.filter(is_published=True), projects=_public_projects().filter(accepting_contributors=True)[:4], events=_public_events()[:3], community_lead=_public_leaders().filter(role="Community Lead").first()))


def academy(request):
    programmes = Programme.objects.filter(programme_type="academy", is_published=True).prefetch_related("cohorts")
    return render(request, "pages/academy.html", _base_context("academy", programmes=programmes, projects=_public_projects().filter(programme__programme_type="academy")[:4], academy_lead=_public_leaders().filter(role="Academy Lead").first()))


def buildlab(request):
    programmes = Programme.objects.filter(programme_type="buildlab", is_published=True).prefetch_related("cohorts")
    return render(request, "pages/buildlab.html", _base_context("buildlab", programmes=programmes, projects=_public_projects().filter(programme__programme_type="buildlab")[:6], updates=ProjectUpdate.objects.filter(status="published", category="buildlab")[:4]))


def about(request):
    return render(request, "pages/about.html", _base_context("about", digi02_url=settings.PARTNER_URL_DIGI02, nethawk_url=settings.PARTNER_URL_NETHAWK, leaders=_public_leaders()[:3]))


def leadership(request):
    return render(request, "pages/leadership.html", _base_context("about", leaders=_public_leaders()))


def projects(request):
    queryset = _public_projects().prefetch_related("milestones")
    query = request.GET.get("q", "").strip()
    stage = request.GET.get("stage", "").strip()
    category = request.GET.get("category", "").strip()
    contribution = request.GET.get("contribution", "")
    if query:
        queryset = queryset.filter(Q(title__icontains=query) | Q(summary__icontains=query) | Q(technologies__icontains=query))
    if stage:
        queryset = queryset.filter(stage=stage)
    if category:
        queryset = queryset.filter(category=category)
    if contribution == "open":
        queryset = queryset.filter(accepting_contributors=True)
    return render(request, "pages/projects.html", _base_context("projects", page_obj=Paginator(queryset, 9).get_page(request.GET.get("page")), stages=Project.STAGE_CHOICES, categories=_public_projects().exclude(category="").values_list("category", flat=True).distinct(), filters={"q": query, "stage": stage, "category": category, "contribution": contribution}))


def project_detail(request, slug):
    project = get_object_or_404(_public_projects().prefetch_related("milestones", "updates"), slug=slug)
    updates = project.updates.filter(status="published", published_at__lte=timezone.now())
    related = _public_projects().filter(category=project.category).exclude(pk=project.pk)[:3]
    return render(request, "pages/project_detail.html", _base_context("projects", project=project, updates=updates, related_projects=related))


def updates(request):
    category = request.GET.get("category", "")
    queryset = ProjectUpdate.objects.filter(status="published", published_at__lte=timezone.now()).select_related("project", "programme", "author")
    if category:
        queryset = queryset.filter(category=category)
    return render(request, "pages/updates.html", _base_context("updates", page_obj=Paginator(queryset, 10).get_page(request.GET.get("page")), categories=ProjectUpdate.CATEGORY_CHOICES, selected_category=category))


@login_required
def submit_update(request):
    if request.method == "POST":
        form = ProjectUpdateForm(request.POST, request.FILES)
        if form.is_valid():
            form.save(author=request.user)
            messages.success(request, "Your update was submitted for staff review.")
            return redirect("pages:updates")
    else:
        form = ProjectUpdateForm()
    return render(request, "pages/update_submit.html", _base_context("updates", form=form))


def events(request):
    queryset = _public_events().order_by("start_date", "title")
    return render(request, "pages/events.html", _base_context("events", event_items=queryset))


def event_detail(request, slug):
    event = get_object_or_404(_public_events().prefetch_related("sections"), slug=slug)
    return render(request, "pages/event_detail.html", _base_context("events", event=event))


def event_register(request, slug):
    event = get_object_or_404(_public_events(), slug=slug)
    if not event.registration_is_open:
        messages.error(request, "Registration is not currently open for this event.")
        return redirect("pages:event_detail", slug=event.slug)
    if request.method == "POST":
        if _rate_limited(request, f"event:{event.pk}"):
            return render(request, "429.html", status=429)
        with transaction.atomic():
            event = get_object_or_404(_public_events().select_for_update(), pk=event.pk)
            if event.capacity and not event.allow_waitlist and event.registrations.filter(status="registered").count() >= event.capacity:
                messages.error(request, "This event has reached capacity and does not have a waitlist.")
                return redirect("pages:event_detail", slug=event.slug)
            form = EventRegistrationForm(request.POST, event=event)
            if form.is_valid():
                registration = form.save()
                request.session["registration_reference"] = registration.reference
                return redirect("pages:event_registration_success", slug=event.slug)
        messages.error(request, "Please correct the highlighted fields.")
    else:
        form = EventRegistrationForm(event=event)
    return render(request, "pages/event_register.html", _base_context("events", event=event, form=form))


def event_register_legacy(request, pk):
    event = get_object_or_404(_public_events(), pk=pk)
    return redirect("pages:event_register", slug=event.slug, permanent=True)


def event_registration_success(request, slug):
    event = get_object_or_404(_public_events(), slug=slug)
    reference = request.session.pop("registration_reference", None)
    if not reference:
        return redirect("pages:event_detail", slug=event.slug)
    return render(request, "pages/event_registration_success.html", _base_context("events", event=event, reference=reference))


def stories(request):
    queryset = _public_stories()
    category = request.GET.get("category", "")
    if category:
        queryset = queryset.filter(category=category)
    return render(request, "pages/stories.html", _base_context("stories", page_obj=Paginator(queryset, 9).get_page(request.GET.get("page")), categories=_public_stories().exclude(category="").values_list("category", flat=True).distinct(), selected_category=category))


def story_detail(request, slug):
    story = get_object_or_404(_public_stories(), slug=slug)
    related = _public_stories().filter(category=story.category).exclude(pk=story.pk)[:3]
    return render(request, "pages/story_detail.html", _base_context("stories", story=story, related_stories=related))


def gallery(request):
    items = GalleryImage.objects.filter(is_published=True).select_related("event")
    return render(request, "pages/gallery.html", _base_context("gallery", page_obj=Paginator(items, 18).get_page(request.GET.get("page"))))


def join(request):
    if request.method == "POST":
        if _rate_limited(request, "community"):
            return render(request, "429.html", status=429)
        form = JoinSubmissionForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Your community application has been received.")
            return redirect("pages:join")
        messages.error(request, "Please correct the highlighted fields.")
    else:
        form = JoinSubmissionForm()
    return render(request, "pages/join.html", _base_context("join", form=form, nigeria_locations=NIGERIA_LOCATIONS))


ENQUIRY_LABELS = dict(Enquiry.TYPE_CHOICES)


def enquiry(request, enquiry_type):
    if enquiry_type not in ENQUIRY_LABELS:
        return render(request, "404.html", status=404)
    if request.method == "POST":
        if _rate_limited(request, f"enquiry:{enquiry_type}"):
            return render(request, "429.html", status=429)
        form = EnquiryForm(request.POST, enquiry_type=enquiry_type)
        if form.is_valid():
            form.save()
            messages.success(request, f"Your {ENQUIRY_LABELS[enquiry_type].lower()} has been received.")
            return redirect("pages:enquiry", enquiry_type=enquiry_type)
    else:
        form = EnquiryForm(enquiry_type=enquiry_type)
    return render(request, "pages/enquiry.html", _base_context(enquiry_type, form=form, enquiry_type=enquiry_type, enquiry_label=ENQUIRY_LABELS[enquiry_type]))


def sponsor(request):
    return redirect("pages:enquiry", enquiry_type="sponsor", permanent=True)


def privacy(request):
    return render(request, "pages/privacy.html", _base_context("privacy"))


class DashboardLoginView(LoginView):
    template_name = "dashboard/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        return reverse_lazy("pages:dashboard_home") if self.request.user.is_staff else reverse_lazy("pages:home")


@require_POST
@login_required
def dashboard_logout(request):
    logout(request)
    return redirect("pages:home")


@staff_member_required(login_url="pages:dashboard_login")
def dashboard_home(request):
    can_view_applications = request.user.has_perm("pages.view_joinsubmission")
    return render(request, "dashboard/home.html", _base_context("dashboard", section="home", events_count=Event.objects.filter(status="published").count(), gallery_count=GalleryImage.objects.filter(is_published=True).count(), join_count=JoinSubmission.objects.filter(status="new").count() if can_view_applications else 0, blog_count=BlogPost.objects.filter(status="published").count(), projects_count=Project.objects.filter(is_archived=False).count(), updates_pending=ProjectUpdate.objects.filter(status="submitted").count(), enquiry_count=Enquiry.objects.filter(status="new").count() if request.user.has_perm("pages.view_enquiry") else 0, recent_submissions=JoinSubmission.objects.all()[:8] if can_view_applications else []))


@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.view_event", raise_exception=True)
def dashboard_events(request):
    if request.method == "POST" and not request.user.has_perm("pages.add_event"):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    form = EventForm(request.POST or None, request.FILES or None) if request.user.has_perm("pages.add_event") else None
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Event created successfully.")
        return redirect("pages:dashboard_events")
    return render(request, "dashboard/events.html", _base_context("dashboard", section="events", form=form, items=Event.objects.all()))


@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.change_event", raise_exception=True)
def dashboard_event_edit(request, pk):
    item = get_object_or_404(Event, pk=pk)
    form = EventForm(request.POST or None, request.FILES or None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Event updated.")
        return redirect("pages:dashboard_events")
    return render(request, "dashboard/events.html", _base_context("dashboard", section="events", form=form, items=Event.objects.all(), editing=item))


@require_POST
@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.delete_event", raise_exception=True)
def dashboard_event_delete(request, pk):
    item = get_object_or_404(Event, pk=pk)
    item.status, item.is_published = "archived", False
    item.save(update_fields=["status", "is_published"])
    messages.success(request, f"{item.title} was archived.")
    return redirect("pages:dashboard_events")


@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.view_galleryimage", raise_exception=True)
def dashboard_gallery(request):
    if request.method == "POST" and not request.user.has_perm("pages.add_galleryimage"):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    form = GalleryImageForm(request.POST or None, request.FILES or None) if request.user.has_perm("pages.add_galleryimage") else None
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, "Gallery item created successfully."); return redirect("pages:dashboard_gallery")
    return render(request, "dashboard/gallery.html", _base_context("dashboard", section="gallery", form=form, items=GalleryImage.objects.all()))


@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.change_galleryimage", raise_exception=True)
def dashboard_gallery_edit(request, pk):
    item = get_object_or_404(GalleryImage, pk=pk)
    form = GalleryImageForm(request.POST or None, request.FILES or None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, "Gallery item updated."); return redirect("pages:dashboard_gallery")
    return render(request, "dashboard/gallery.html", _base_context("dashboard", section="gallery", form=form, items=GalleryImage.objects.all(), editing=item))


@require_POST
@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.delete_galleryimage", raise_exception=True)
def dashboard_gallery_delete(request, pk):
    item = get_object_or_404(GalleryImage, pk=pk); name = item.title; item.delete()
    messages.success(request, f"{name} was deleted.")
    return redirect("pages:dashboard_gallery")


@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.view_blogpost", raise_exception=True)
def dashboard_blog(request):
    if request.method == "POST" and not request.user.has_perm("pages.add_blogpost"):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    form = BlogPostForm(request.POST or None, request.FILES or None) if request.user.has_perm("pages.add_blogpost") else None
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False); item.author = request.user; item.save(); messages.success(request, "Story created successfully."); return redirect("pages:dashboard_blog")
    return render(request, "dashboard/blog.html", _base_context("dashboard", section="blog", form=form, items=BlogPost.objects.all()))


@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.change_blogpost", raise_exception=True)
def dashboard_blog_edit(request, pk):
    item = get_object_or_404(BlogPost, pk=pk); form = BlogPostForm(request.POST or None, request.FILES or None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, "Story updated."); return redirect("pages:dashboard_blog")
    return render(request, "dashboard/blog.html", _base_context("dashboard", section="blog", form=form, items=BlogPost.objects.all(), editing=item))


@require_POST
@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.delete_blogpost", raise_exception=True)
def dashboard_blog_delete(request, pk):
    item = get_object_or_404(BlogPost, pk=pk); item.status, item.is_published = "archived", False; item.save(update_fields=["status", "is_published"])
    messages.success(request, f"{item.title} was archived.")
    return redirect("pages:dashboard_blog")


@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.view_leadershipmember", raise_exception=True)
def dashboard_leadership(request):
    if request.method == "POST" and not request.user.has_perm("pages.add_leadershipmember"):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    form = LeadershipMemberForm(request.POST or None, request.FILES or None) if request.user.has_perm("pages.add_leadershipmember") else None
    if request.method == "POST" and form and form.is_valid():
        form.save()
        messages.success(request, "Leadership profile created.")
        return redirect("pages:dashboard_leadership")
    return render(request, "dashboard/leadership.html", _base_context("dashboard", section="leadership", form=form, items=LeadershipMember.objects.all()))


@require_POST
@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.change_leadershipmember", raise_exception=True)
def dashboard_leadership_archive(request, pk):
    item = get_object_or_404(LeadershipMember, pk=pk)
    item.is_archived, item.is_published = True, False
    item.save(update_fields=["is_archived", "is_published", "updated_at"])
    messages.success(request, f"{item.full_name}'s profile was archived.")
    return redirect("pages:dashboard_leadership")


@staff_member_required(login_url="pages:dashboard_login")
def dashboard_projects(request):
    if not request.user.has_perm("pages.view_project"):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    form = ProjectForm(request.POST or None, request.FILES or None) if request.user.has_perm("pages.add_project") else None
    if request.method == "POST" and form and form.is_valid():
        form.save(); messages.success(request, "Project created."); return redirect("pages:dashboard_projects")
    return render(request, "dashboard/projects.html", _base_context("dashboard", section="projects", form=form, items=Project.objects.all()))


@require_POST
@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.delete_project", raise_exception=True)
def dashboard_project_archive(request, pk):
    item = get_object_or_404(Project, pk=pk); item.is_archived, item.is_published = True, False; item.save(update_fields=["is_archived", "is_published"])
    messages.success(request, f"{item.title} was archived.")
    return redirect("pages:dashboard_projects")


@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.view_projectupdate", raise_exception=True)
def dashboard_updates(request):
    return render(request, "dashboard/updates.html", _base_context("dashboard", section="updates", items=ProjectUpdate.objects.select_related("project", "author")))


@require_POST
@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.change_projectupdate", raise_exception=True)
def dashboard_update_publish(request, pk):
    item = get_object_or_404(ProjectUpdate, pk=pk); item.status = "published"; item.published_at = timezone.now(); item.reviewer = request.user; item.save(update_fields=["status", "published_at", "reviewer"])
    messages.success(request, f"{item.title} is now public.")
    return redirect("pages:dashboard_updates")


@staff_member_required(login_url="pages:dashboard_login")
@permission_required("pages.view_joinsubmission", raise_exception=True)
def dashboard_submissions(request):
    registrations = EventRegistration.objects.select_related("event") if request.user.has_perm("pages.view_eventregistration") else []
    enquiries = Enquiry.objects.all() if request.user.has_perm("pages.view_enquiry") else []
    return render(request, "dashboard/submissions.html", _base_context("dashboard", section="submissions", items=JoinSubmission.objects.all(), event_registrations=registrations, enquiries=enquiries))


def robots(request):
    sitemap_url = request.build_absolute_uri(reverse("pages:sitemap"))
    return HttpResponse(f"User-agent: *\nAllow: /\nDisallow: /dashboard/\nSitemap: {sitemap_url}\n", content_type="text/plain")


def sitemap(request):
    static_names = ["home", "ecosystem", "community", "academy", "buildlab", "projects", "updates", "events", "stories", "gallery", "about", "join", "privacy"]
    urls = [request.build_absolute_uri(reverse(f"pages:{name}")) for name in static_names]
    urls += [request.build_absolute_uri(reverse("pages:project_detail", kwargs={"slug": item.slug})) for item in _public_projects()]
    urls += [request.build_absolute_uri(reverse("pages:event_detail", kwargs={"slug": item.slug})) for item in _public_events()]
    urls += [request.build_absolute_uri(reverse("pages:story_detail", kwargs={"slug": item.slug})) for item in _public_stories()]
    body = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{url}</loc></url>" for url in urls) + "</urlset>"
    return HttpResponse(body, content_type="application/xml")


def error_400(request, exception=None):
    return render(request, "400.html", status=400)


def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_404(request, exception=None):
    return render(request, "404.html", status=404)


def error_500(request):
    return render(request, "500.html", status=500)
