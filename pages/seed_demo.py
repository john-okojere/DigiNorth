from datetime import timedelta
from urllib.parse import quote

from django.utils import timezone
from django.utils.text import slugify

from pages.models import BlogPost, Event, GalleryImage, JoinSubmission


def img(name: str) -> str:
    return "/static/images/" + quote(name)


def run():
    now = timezone.now()
    today = now.date()

    # Reset demo tables except events already seeded by user flow
    GalleryImage.objects.all().delete()
    BlogPost.objects.all().delete()
    JoinSubmission.objects.all().delete()

    if not Event.objects.exists():
        events_data = [
            {
                "title": "HackDThon 2026",
                "summary": "A 3-day hackathon focused on AI, web platforms, and civic tech products built by Northern innovators.",
                "start_date": today + timedelta(days=45),
                "end_date": today + timedelta(days=48),
                "location": "The Hub Auditorium Center, Bypass Rd Mando",
                "registration_url": "/join/",
                "cover_image_url": img("Rectangle 16.png"),
                "is_published": True,
                "is_featured": True,
            },
            {
                "title": "DiNorthFest 2026",
                "summary": "Annual community festival with talks, demos, networking, and mentorship tracks for builders.",
                "start_date": today + timedelta(days=90),
                "end_date": today + timedelta(days=91),
                "location": "Arewa Innovation Arena, Kaduna",
                "registration_url": "/join/",
                "cover_image_url": img("Rectangle 21.png"),
                "is_published": True,
                "is_featured": True,
            },
            {
                "title": "Builders Sprint: Product Weekend",
                "summary": "A weekend sprint where teams prototype and pitch practical solutions for local challenges.",
                "start_date": today + timedelta(days=22),
                "end_date": today + timedelta(days=23),
                "location": "CoLab North, Kano",
                "registration_url": "/join/",
                "cover_image_url": img("Rectangle 21 (1).png"),
                "is_published": True,
                "is_featured": False,
            },
            {
                "title": "Frontend & Design Jam",
                "summary": "Hands-on sessions on UI systems, accessibility, and production-ready frontend workflows.",
                "start_date": today + timedelta(days=12),
                "end_date": today + timedelta(days=12),
                "location": "Digital Skills Hub, Zaria",
                "registration_url": "/join/",
                "cover_image_url": img("Rectangle 21 (2).png"),
                "is_published": True,
                "is_featured": False,
            },
            {
                "title": "Open Source North Meetup",
                "summary": "Community meetup for contributors, maintainers, and first-time open-source participants.",
                "start_date": today + timedelta(days=6),
                "end_date": today + timedelta(days=6),
                "location": "TechPoint Center, Abuja",
                "registration_url": "/join/",
                "cover_image_url": img("Rectangle 21 (3).png"),
                "is_published": True,
                "is_featured": False,
            },
        ]
        for entry in events_data:
            entry["slug"] = slugify(entry["title"])
            Event.objects.create(**entry)

    emap = {e.slug: e for e in Event.objects.all()}
    hack_event = emap.get("hackdthon-2026") or Event.objects.first()
    fest_event = emap.get("dinorthfest-2026") or Event.objects.first()

    gallery_data = [
        ("VR Experience", "Rectangle 26 (1).png", "hackdthon", 1),
        ("Outdoor Networking", "Rectangle 26 (2).png", "hackdthon", 2),
        ("Team Collaboration", "Rectangle 26 (3).png", "hackdthon", 3),
        ("Culture & Style", "Rectangle 26 (4).png", "dinorthfest", 4),
        ("Community Portrait", "Rectangle 26 (5).png", "dinorthfest", 5),
        ("Immersive Demo", "Rectangle 26 (6).png", "hackdthon", 6),
        ("Main Stage", "Rectangle 26 (7).png", "dinorthfest", 7),
        ("Networking Hall", "Rectangle 26 (8).png", "all", 8),
        ("Speaker Highlight", "Rectangle 26 (9).png", "all", 9),
    ]
    for title, file_name, category, order in gallery_data:
        GalleryImage.objects.create(
            title=title,
            image_url=img(file_name),
            category=category,
            event=hack_event if category == "hackdthon" else fest_event,
            is_published=True,
            sort_order=order,
        )

    blog_data = [
        {
            "title": "How DigiNorth Is Building the Next Generation of Builders",
            "excerpt": "A short look at the programs, people, and systems shaping practical innovation in the North.",
            "body": "DigiNorth is focused on practical learning, real collaboration, and long-term community growth. Through events, workshops, and mentorship, we help people move from ideas to impact with confidence.",
            "cover_image_url": img("Frame 2147226684 (1).png"),
            "is_published": True,
            "published_at": now,
        },
        {
            "title": "What to Expect at HackDThon 2026",
            "excerpt": "Tracks, sessions, and how teams can prepare for a high-impact build weekend.",
            "body": "HackDThon 2026 is designed for builders across software, design, and product. Participants will ship prototypes, receive mentor feedback, and present solutions to real challenges.",
            "cover_image_url": img("Frame 2147226685 (1).png"),
            "is_published": True,
            "published_at": now - timedelta(days=3),
        },
        {
            "title": "Community First: Why Collaboration Wins",
            "excerpt": "Strong ecosystems are built by people who share knowledge and support each other.",
            "body": "Our model is simple: open learning, practical projects, and collective progress. Collaboration makes technical communities resilient and future-ready.",
            "cover_image_url": img("Frame 2147226687.png"),
            "is_published": True,
            "published_at": now - timedelta(days=7),
        },
    ]
    for post in blog_data:
        post["slug"] = slugify(post["title"])
        BlogPost.objects.create(**post)

    submissions = [
        ("Aisha Musa", "aisha@example.com", "Frontend Development", "yes", "I want to learn React and UI systems", True),
        ("Ibrahim Sani", "ibrahim@example.com", "Backend Development", "no", "I want to improve API architecture", True),
        ("Zainab Yusuf", "zainab@example.com", "Data Analysis", "yes", "I want to learn ML basics and dashboards", True),
        ("Chinedu Okoli", "chinedu@example.com", "Product Design", "no", "I want to grow in product thinking and UX research", True),
    ]
    for full_name, email, tech_skill, is_new_to_tech, learning_goal, consent in submissions:
        JoinSubmission.objects.create(
            full_name=full_name,
            email=email,
            tech_skill=tech_skill,
            is_new_to_tech=is_new_to_tech,
            learning_goal=learning_goal,
            consent=consent,
        )

    print(
        "Seed complete:",
        Event.objects.count(),
        "events,",
        GalleryImage.objects.count(),
        "gallery,",
        BlogPost.objects.count(),
        "blog posts,",
        JoinSubmission.objects.count(),
        "submissions",
    )


run()
