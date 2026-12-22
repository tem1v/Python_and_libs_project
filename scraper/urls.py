from django.urls import path

from . import views

app_name = "scraper"

urlpatterns = [
    path("logs/", views.logs, name="logs"),
    path("run/", views.run, name="run"),
    path("run-link/", views.run_link, name="run_link"),
]
