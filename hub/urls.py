from django.urls import path

from . import views

app_name = "hub"

urlpatterns = [
    path("", views.home, name="home"),
    path("clock-in/", views.clock_in, name="clock_in"),
    path("logout/", views.hub_logout, name="logout"),
]
