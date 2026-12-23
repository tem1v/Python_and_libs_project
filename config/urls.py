from django.contrib import admin
from django.urls import include, path

from .health import healthz

urlpatterns = [
    path("healthz/", healthz, name="healthz"),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("favorites/", include("favorites.urls")),
    path("estimate/", include("estimate.urls")),
    path("analytics/", include("analytics.urls")),
    path("scraper/", include("scraper.urls")),
    path("", include("catalog.urls")),
]
