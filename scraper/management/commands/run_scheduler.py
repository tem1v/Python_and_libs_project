"""Long-running scheduler: runs all enabled parsers at SCRAPER_SCHEDULE times.

Used by the `scheduler` service in docker-compose:
    python manage.py run_scheduler           # wait for schedule, run forever
    python manage.py run_scheduler --now     # run once immediately, then follow schedule
    python manage.py run_scheduler --once    # run once immediately and exit
"""
import signal
import time

from django.core.management.base import BaseCommand
from django.utils import timezone

from scraper import runner, schedule
from scraper.db import close_idle_connections
from scraper.models import ScrapingLog


class Command(BaseCommand):
    help = "Run parsers automatically by schedule (SCRAPER_SCHEDULE)"

    def add_arguments(self, parser):
        parser.add_argument("--now", action="store_true", help="run immediately on start")
        parser.add_argument("--once", action="store_true", help="run once immediately and exit")

    def handle(self, *args, **options):
        self._stop = False
        signal.signal(signal.SIGTERM, self._on_stop)
        signal.signal(signal.SIGINT, self._on_stop)

        if options["once"]:
            self.run_cycle()
            return
        if options["now"]:
            self.run_cycle()

        if not schedule.schedule_times():
            self.stdout.write("SCRAPER_SCHEDULE is empty — scheduler disabled, sleeping.")
        while not self._stop:
            nxt = schedule.next_run()
            if nxt is None:
                self._sleep(3600)
                continue
            self.stdout.write(f"Next scheduled run: {timezone.localtime(nxt):%Y-%m-%d %H:%M %Z}")
            while not self._stop and timezone.now() < nxt:
                self._sleep(min(30, (nxt - timezone.now()).total_seconds()))
            if not self._stop:
                self.run_cycle()

    def run_cycle(self):
        close_idle_connections()
        if runner.has_active_run():
            self.stdout.write(self.style.WARNING("Another scraping run is in progress — skipped"))
            return []
        logs = runner.run_all(trigger=ScrapingLog.Trigger.SCHEDULE)
        for log in logs:
            self.stdout.write(
                f"{log.parser_key}: {log.get_status_display()} — saved {log.items_saved}, errors {log.errors_count}"
            )
        self.after_run(logs)
        close_idle_connections()
        return logs

    def after_run(self, logs):
        """After scraping: email users about price drops on their favorites."""
        from favorites.notifications import notify_price_drops

        try:
            sent = notify_price_drops()
            self.stdout.write(f"Price drop emails sent: {sent}")
        except Exception as exc:  # notifications must not kill the scheduler
            self.stderr.write(f"Price alerts failed: {exc}")

    def _sleep(self, seconds):
        if seconds > 0:
            time.sleep(seconds)

    def _on_stop(self, *_):
        self.stdout.write("Stopping scheduler...")
        self._stop = True
