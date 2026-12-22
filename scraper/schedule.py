"""Daily schedule for automatic scraping.

SCRAPER_SCHEDULE="03:00,15:00" — run every day at these local times
(TIME_ZONE from settings). Empty value disables the schedule.
"""
from datetime import datetime, time, timedelta

from django.conf import settings
from django.utils import timezone


def parse_times(value: str | None) -> list[time]:
    """'03:00, 15:30' -> [time(3, 0), time(15, 30)]. Raises ValueError on bad input."""
    result = []
    for chunk in (value or "").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        hours, _, minutes = chunk.partition(":")
        result.append(time(int(hours), int(minutes or 0)))
    return sorted(set(result))


def schedule_times() -> list[time]:
    return parse_times(settings.SCRAPER_SCHEDULE)


def next_run(now: datetime | None = None, times: list[time] | None = None) -> datetime | None:
    """Nearest scheduled moment strictly after ``now`` (aware datetime)."""
    times = schedule_times() if times is None else times
    if not times:
        return None
    now = timezone.localtime(now or timezone.now())
    for day in (0, 1):
        date = (now + timedelta(days=day)).date()
        for t in times:
            candidate = timezone.make_aware(datetime.combine(date, t), now.tzinfo)
            if candidate > now:
                return candidate
    return None  # pragma: no cover


def describe() -> str:
    times = schedule_times()
    if not times:
        return "выключен"
    return "ежедневно в " + ", ".join(t.strftime("%H:%M") for t in times)
