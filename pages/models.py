from uuid import uuid4

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from .utils import save_with_unique_slug
from .validators import validate_public_image
from .storage import private_evidence_storage


class Event(models.Model):
    FORMAT_CHOICES = (("physical", "Physical"), ("online", "Online"), ("hybrid", "Hybrid"))
    STATUS_CHOICES = (("draft", "Draft"), ("published", "Published"), ("archived", "Archived"))
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True, blank=True, allow_unicode=True)
    summary = models.TextField()
    description = models.TextField(blank=True)
    event_type = models.CharField(max_length=80, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    display_date_label = models.CharField(max_length=80, blank=True, help_text="For example: October 2026")
    date_is_tba = models.BooleanField(default=False, verbose_name="Exact date is to be announced")
    registration_opens_at = models.DateTimeField(null=True, blank=True)
    registration_closes_at = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=220, blank=True)
    city = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80, blank=True)
    format = models.CharField(max_length=10, choices=FORMAT_CHOICES, default="physical")
    registration_url = models.URLField(blank=True)
    capacity = models.PositiveIntegerField(null=True, blank=True)
    allow_waitlist = models.BooleanField(default=True)
    cover_image = models.FileField(upload_to="events/", blank=True, validators=[validate_public_image])
    cover_image_url = models.URLField(blank=True)
    image_alt = models.CharField(max_length=180, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="published")
    is_published = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start_date", "title"]
        indexes = [models.Index(fields=["status", "start_date"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        return save_with_unique_slug(self, self.title, lambda: super(Event, self).save(*args, **kwargs))

    @property
    def public(self):
        return self.is_published and self.status == "published"

    @property
    def registration_is_open(self):
        now = timezone.now()
        if not self.public:
            return False
        if self.registration_opens_at and now < self.registration_opens_at:
            return False
        if self.registration_closes_at and now > self.registration_closes_at:
            return False
        if self.capacity and self.registrations.filter(status="registered").count() >= self.capacity:
            return self.allow_waitlist
        return True

    @property
    def date_label(self):
        if self.display_date_label:
            return self.display_date_label
        if self.date_is_tba or not self.start_date:
            return "Date to be announced"
        return self.start_date.strftime("%d %B %Y")


class GalleryImage(models.Model):
    CATEGORY_CHOICES = (("all", "All"), ("hackdthon", "Hackathon"), ("dinorthfest", "DigiNorth Festival"))
    title = models.CharField(max_length=140)
    image = models.FileField(upload_to="gallery/", blank=True, validators=[validate_public_image])
    image_url = models.URLField(blank=True)
    image_alt = models.CharField(max_length=180, blank=True)
    caption = models.TextField(blank=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="all")
    event = models.ForeignKey(Event, on_delete=models.SET_NULL, null=True, blank=True)
    is_published = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "-created_at"]

    def __str__(self):
        return self.title


class EventSection(models.Model):
    SECTION_CHOICES = (
        ("theme", "Theme"), ("tracks", "Tracks"), ("eligibility", "Eligibility"),
        ("schedule", "Schedule or agenda"), ("speakers", "Speakers, judges, or mentors"),
        ("prizes", "Prizes"), ("partners", "Partners and sponsors"), ("faq", "Frequently asked questions"),
        ("showcase", "Showcase or exhibition"), ("career", "Career programme"),
        ("investment", "Investor engagement"), ("report", "Event report"), ("announcement", "Announcement"),
    )
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="sections")
    section_type = models.CharField(max_length=16, choices=SECTION_CHOICES)
    heading = models.CharField(max_length=160)
    body = models.TextField()
    sort_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=False)

    class Meta:
        ordering = ["sort_order", "pk"]

    def __str__(self):
        return f"{self.event.title} — {self.heading}"


class JoinSubmission(models.Model):
    NEW_TO_TECH_CHOICES = (("yes", "Yes"), ("no", "No"))
    STATUS_CHOICES = (("new", "New"), ("reviewing", "Reviewing"), ("accepted", "Accepted"), ("declined", "Declined"), ("archived", "Archived"))
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    email = models.EmailField()
    state = models.CharField(max_length=30)
    city = models.CharField(max_length=60)
    tech_skill = models.CharField(max_length=150, default="Not specified")
    is_new_to_tech = models.CharField(max_length=3, choices=NEW_TO_TECH_CHOICES, default="no")
    learning_goal = models.TextField(default="Not specified")
    consent = models.BooleanField(default=False)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="new")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"{self.full_name} ({self.email})"


class EventRegistration(models.Model):
    STATUS_CHOICES = (("registered", "Registered"), ("waitlist", "Waitlist"), ("cancelled", "Cancelled"))
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="registrations")
    full_name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=40, blank=True)
    note = models.TextField(blank=True)
    privacy_consent = models.BooleanField(default=False)
    reference = models.CharField(max_length=16, unique=True, editable=False, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="registered")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["event", "email"], name="unique_event_email")]

    def __str__(self):
        return f"{self.full_name} — {self.event.title}"

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        if not self.reference:
            self.reference = uuid4().hex[:12].upper()
        super().save(*args, **kwargs)


class BlogPost(models.Model):
    STATUS_CHOICES = (("draft", "Draft"), ("published", "Published"), ("archived", "Archived"))
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True, blank=True, allow_unicode=True)
    excerpt = models.TextField(blank=True)
    body = models.TextField()
    category = models.CharField(max_length=80, blank=True)
    tags = models.CharField(max_length=240, blank=True, help_text="Comma-separated tags")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    cover_image = models.FileField(upload_to="blog/", blank=True, validators=[validate_public_image])
    cover_image_url = models.URLField(blank=True)
    image_alt = models.CharField(max_length=180, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="published")
    is_published = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    published_at = models.DateTimeField(default=timezone.now)
    seo_title = models.CharField(max_length=70, blank=True)
    meta_description = models.CharField(max_length=160, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-published_at", "-created_at"]
        indexes = [models.Index(fields=["status", "published_at"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        return save_with_unique_slug(self, self.title, lambda: super(BlogPost, self).save(*args, **kwargs))

    @property
    def reading_time(self):
        return max(1, round(len(self.body.split()) / 220))


class SiteMetric(models.Model):
    label = models.CharField(max_length=80)
    value = models.CharField(max_length=40)
    description = models.CharField(max_length=160, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=False)

    class Meta:
        ordering = ["sort_order", "label"]

    def __str__(self):
        return f"{self.label}: {self.value}"


class LeadershipMember(models.Model):
    """A public-facing DigiNorth leadership profile.

    ``portrait_static_path`` permits the editorial team to use a vetted local
    repository image while retaining the safer uploaded-image workflow.
    Uploaded portraits take precedence in templates.
    """

    full_name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=180, unique=True, blank=True, allow_unicode=True)
    role = models.CharField(max_length=120)
    ecosystem_area = models.CharField(max_length=140)
    portrait = models.FileField(upload_to="leadership/", blank=True, validators=[validate_public_image])
    portrait_static_path = models.CharField(max_length=255, blank=True, help_text="Optional vetted image path within static/images/.")
    portrait_alt_text = models.CharField(max_length=180, blank=True)
    portrait_focal_position = models.CharField(max_length=40, default="center center", help_text="CSS object-position, e.g. center 30%.")
    short_bio = models.TextField(blank=True)
    full_bio = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_published = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)
    linkedin_url = models.URLField(blank=True)
    website_url = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "full_name"]
        indexes = [models.Index(fields=["is_published", "is_archived", "is_featured"])]

    def __str__(self):
        return f"{self.full_name} — {self.role}"

    def save(self, *args, **kwargs):
        return save_with_unique_slug(self, self.full_name, lambda: super(LeadershipMember, self).save(*args, **kwargs))

    @property
    def initials(self):
        return "".join(part[0].upper() for part in self.full_name.split() if part)[:2]


class Discipline(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


class Programme(models.Model):
    TYPE_CHOICES = (("academy", "Emerging Technologies Academy"), ("buildlab", "DigiNorth BuildLab"), ("community", "Community"))
    STATUS_CHOICES = (("planned", "Planned"), ("open", "Applications open"), ("active", "Active"), ("completed", "Completed"), ("archived", "Archived"))
    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True, blank=True, allow_unicode=True)
    programme_type = models.CharField(max_length=12, choices=TYPE_CHOICES)
    summary = models.TextField()
    methodology = models.TextField(blank=True)
    duration = models.CharField(max_length=80, blank=True)
    level = models.CharField(max_length=80, blank=True)
    format = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="planned")
    applications_open = models.BooleanField(default=False)
    is_published = models.BooleanField(default=False)

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        return save_with_unique_slug(self, self.name, lambda: super(Programme, self).save(*args, **kwargs))


class Cohort(models.Model):
    programme = models.ForeignKey(Programme, on_delete=models.CASCADE, related_name="cohorts")
    name = models.CharField(max_length=140)
    slug = models.SlugField(max_length=180, unique=True, blank=True, allow_unicode=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Programme.STATUS_CHOICES, default="planned")
    applications_open = models.BooleanField(default=False)
    is_published = models.BooleanField(default=False)

    class Meta:
        ordering = ["-start_date", "name"]

    def __str__(self):
        return f"{self.programme.name} — {self.name}"

    def save(self, *args, **kwargs):
        return save_with_unique_slug(self, f"{self.programme.name}-{self.name}", lambda: super(Cohort, self).save(*args, **kwargs))


class Project(models.Model):
    STAGE_CHOICES = tuple((value, value) for value in ("Discovery", "Research", "Design", "Prototype", "MVP", "Testing", "Deployed", "Scaling", "Completed", "Archived"))
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True, blank=True, allow_unicode=True)
    summary = models.TextField()
    problem_statement = models.TextField()
    proposed_solution = models.TextField(blank=True)
    why_it_matters = models.TextField(blank=True)
    target_users = models.CharField(max_length=240, blank=True)
    category = models.CharField(max_length=100, blank=True)
    stage = models.CharField(max_length=20, choices=STAGE_CHOICES, default="Discovery")
    progress = models.PositiveSmallIntegerField(default=0, validators=[MinValueValidator(0), MaxValueValidator(100)])
    lead = models.CharField(max_length=140, blank=True)
    technologies = models.CharField(max_length=240, blank=True, help_text="Comma-separated technologies")
    contribution_details = models.TextField(blank=True)
    accepting_contributors = models.BooleanField(default=False)
    demo_url = models.URLField(blank=True)
    repository_url = models.URLField(blank=True)
    cover_image = models.FileField(upload_to="projects/", blank=True, validators=[validate_public_image])
    image_alt = models.CharField(max_length=180, blank=True)
    programme = models.ForeignKey(Programme, on_delete=models.SET_NULL, null=True, blank=True, related_name="projects")
    cohort = models.ForeignKey(Cohort, on_delete=models.SET_NULL, null=True, blank=True, related_name="projects")
    is_published = models.BooleanField(default=False)
    is_featured = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "title"]
        indexes = [models.Index(fields=["is_published", "is_archived", "stage"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        return save_with_unique_slug(self, self.title, lambda: super(Project, self).save(*args, **kwargs))

    @property
    def technology_list(self):
        return [item.strip() for item in self.technologies.split(",") if item.strip()]


class Milestone(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="milestones")
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    target_date = models.DateField(null=True, blank=True)
    completed_at = models.DateField(null=True, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_public = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "target_date"]

    def __str__(self):
        return f"{self.project.title} — {self.title}"


class ProjectUpdate(models.Model):
    STATUS_CHOICES = (("draft", "Draft"), ("submitted", "Submitted"), ("revision", "Needs revision"), ("approved", "Approved"), ("rejected", "Rejected"), ("published", "Published"), ("archived", "Archived"))
    CATEGORY_CHOICES = (("project", "Project"), ("buildlab", "BuildLab"), ("academy", "Academy"), ("community", "Community"), ("research", "Research"), ("event", "Event"), ("milestone", "Milestone"))
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True, blank=True, allow_unicode=True)
    summary = models.TextField()
    work_completed = models.TextField(blank=True)
    learning = models.TextField(blank=True)
    blocker = models.TextField(blank=True)
    next_step = models.TextField(blank=True)
    category = models.CharField(max_length=12, choices=CATEGORY_CHOICES, default="project")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=True, blank=True, related_name="updates")
    programme = models.ForeignKey(Programme, on_delete=models.SET_NULL, null=True, blank=True, related_name="updates")
    cohort = models.ForeignKey(Cohort, on_delete=models.SET_NULL, null=True, blank=True, related_name="updates")
    milestone = models.ForeignKey(Milestone, on_delete=models.SET_NULL, null=True, blank=True, related_name="updates")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="project_updates")
    external_url = models.URLField(blank=True)
    evidence_image = models.FileField(upload_to="updates/", blank=True, validators=[validate_public_image], storage=private_evidence_storage)
    image_alt = models.CharField(max_length=180, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="draft")
    submitted_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_updates")
    review_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-published_at", "-created_at"]
        indexes = [models.Index(fields=["status", "published_at"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        return save_with_unique_slug(self, self.title, lambda: super(ProjectUpdate, self).save(*args, **kwargs))


class Enquiry(models.Model):
    TYPE_CHOICES = (("academy", "Academy application"), ("buildlab", "BuildLab application"), ("mentor", "Mentor application"), ("partner", "Partnership enquiry"), ("sponsor", "Sponsorship enquiry"), ("invest", "Investment enquiry"))
    STATUS_CHOICES = JoinSubmission.STATUS_CHOICES
    enquiry_type = models.CharField(max_length=12, choices=TYPE_CHOICES)
    full_name = models.CharField(max_length=150)
    organisation = models.CharField(max_length=180, blank=True)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    message = models.TextField()
    consent = models.BooleanField(default=False)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="new")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["enquiry_type", "status"])]

    def __str__(self):
        return f"{self.get_enquiry_type_display()} — {self.full_name}"
