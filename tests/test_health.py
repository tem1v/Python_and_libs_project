from unittest import mock

import pytest
from django.db import DatabaseError

from scraper.models import ScrapingLog


@pytest.mark.django_db
def test_healthz_ok(client, settings):
    settings.SCRAPER_SCHEDULE = "03:00"
    ScrapingLog.objects.create(parser_key="maxidom", status="success", finished_at="2026-12-22T10:00:00+03:00")
    resp = client.get("/healthz/")
    data = resp.json()
    assert resp.status_code == 200
    assert data["status"] == "ok" and data["database"] == "ok" and data["migrations"] == "ok"
    assert data["last_scrape"]["parser"] == "maxidom"
    assert data["next_scheduled_scrape"]


@pytest.mark.django_db
def test_healthz_db_down(client):
    with mock.patch("config.health.MigrationExecutor", side_effect=DatabaseError("down")):
        resp = client.get("/healthz/")
    assert resp.status_code == 503 and resp.json()["status"] == "error"
