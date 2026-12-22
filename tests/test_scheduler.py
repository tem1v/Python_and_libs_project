from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from scraper import runner, schedule
from scraper.models import ScrapingLog

MSK = ZoneInfo("Europe/Moscow")


def test_parse_times():
    assert schedule.parse_times("15:30, 03:00,,03:00") == [time(3, 0), time(15, 30)]
    assert schedule.parse_times("") == []
    with pytest.raises(ValueError):
        schedule.parse_times("25:00")


def test_next_run_same_day_and_next_day():
    times = [time(3, 0), time(15, 0)]
    morning = datetime(2026, 12, 9, 10, 0, tzinfo=MSK)
    assert schedule.next_run(morning, times) == datetime(2026, 12, 9, 15, 0, tzinfo=MSK)
    night = datetime(2026, 12, 9, 23, 0, tzinfo=MSK)
    assert schedule.next_run(night, times) == datetime(2026, 12, 10, 3, 0, tzinfo=MSK)
    exactly = datetime(2026, 12, 9, 15, 0, tzinfo=MSK)
    assert schedule.next_run(exactly, times) == datetime(2026, 12, 10, 3, 0, tzinfo=MSK)


def test_schedule_disabled(settings):
    settings.SCRAPER_SCHEDULE = ""
    assert schedule.next_run() is None
    assert schedule.describe() == "выключен"


def test_describe(settings):
    settings.SCRAPER_SCHEDULE = "15:00,03:00"
    assert schedule.describe() == "ежедневно в 03:00, 15:00"


@pytest.mark.django_db
def test_active_run_detected_across_processes():
    assert not runner.has_active_run()
    ScrapingLog.objects.create(parser_key="x", status=ScrapingLog.Status.RUNNING)
    assert runner.has_active_run()
    assert runner.start_in_background(["demo_bs4"]) is False  # second run refused


@pytest.mark.django_db
def test_stale_running_log_is_ignored():
    log = ScrapingLog.objects.create(parser_key="x", status=ScrapingLog.Status.RUNNING)
    ScrapingLog.objects.filter(pk=log.pk).update(started_at=timezone.now() - timedelta(hours=3))
    assert not runner.has_active_run()


@pytest.mark.django_db
def test_scheduler_once_runs_enabled_parsers(settings):
    settings.SCRAPER_ENABLED_PARSERS = ["demo_bs4"]
    call_command("run_scheduler", "--once")
    log = ScrapingLog.objects.get()
    assert log.trigger == ScrapingLog.Trigger.SCHEDULE
    assert log.items_saved == 17


@pytest.mark.django_db
def test_scheduler_skips_when_run_in_progress(settings):
    settings.SCRAPER_ENABLED_PARSERS = ["demo_bs4"]
    ScrapingLog.objects.create(parser_key="manual", status=ScrapingLog.Status.RUNNING)
    call_command("run_scheduler", "--once")
    assert ScrapingLog.objects.count() == 1


@pytest.mark.django_db
def test_cli_run_marked_as_command():
    call_command("run_scrapers", "--parser", "demo_bs4")
    assert ScrapingLog.objects.get().trigger == ScrapingLog.Trigger.COMMAND


@pytest.mark.django_db
def test_logs_page_shows_schedule(client, staff, settings):
    settings.SCRAPER_SCHEDULE = "04:30"
    client.force_login(staff)
    html = client.get(reverse("scraper:logs")).content.decode()
    assert "Ежедневно в 04:30" in html
    assert "Следующий" in html
