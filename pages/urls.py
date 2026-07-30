from django.urls import path

from .views import (
    DashboardLoginView,
    about,
    dashboard_blog,
    dashboard_blog_delete,
    dashboard_blog_edit,
    dashboard_event_delete,
    dashboard_event_edit,
    dashboard_events,
    dashboard_gallery,
    dashboard_gallery_delete,
    dashboard_gallery_edit,
    dashboard_home,
    dashboard_logout,
    dashboard_submissions,
    event_register,
    events,
    gallery,
    home,
    join,
    sponsor,
)

app_name = 'pages'

urlpatterns = [
    path('', home, name='home'),
    path('about/', about, name='about'),
    path('events/', events, name='events'),
    path('events/<int:pk>/register/', event_register, name='event_register'),
    path('gallery/', gallery, name='gallery'),
    path('join/', join, name='join'),
    path('sponsor/', sponsor, name='sponsor'),
    path("dashboard/login/", DashboardLoginView.as_view(), name="dashboard_login"),
    path("dashboard/logout/", dashboard_logout, name="dashboard_logout"),
    path("dashboard/", dashboard_home, name="dashboard_home"),
    path("dashboard/events/", dashboard_events, name="dashboard_events"),
    path("dashboard/events/<int:pk>/edit/", dashboard_event_edit, name="dashboard_event_edit"),
    path("dashboard/events/<int:pk>/delete/", dashboard_event_delete, name="dashboard_event_delete"),
    path("dashboard/gallery/", dashboard_gallery, name="dashboard_gallery"),
    path("dashboard/gallery/<int:pk>/edit/", dashboard_gallery_edit, name="dashboard_gallery_edit"),
    path("dashboard/gallery/<int:pk>/delete/", dashboard_gallery_delete, name="dashboard_gallery_delete"),
    path("dashboard/blog/", dashboard_blog, name="dashboard_blog"),
    path("dashboard/blog/<int:pk>/edit/", dashboard_blog_edit, name="dashboard_blog_edit"),
    path("dashboard/blog/<int:pk>/delete/", dashboard_blog_delete, name="dashboard_blog_delete"),
    path("dashboard/submissions/", dashboard_submissions, name="dashboard_submissions"),
]
