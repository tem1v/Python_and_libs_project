from django.core.management.base import BaseCommand

from scraper.parsers import REGISTRY
from scraper.runner import run_all


class Command(BaseCommand):
    help = "Run store parsers and save results to the database"

    def add_arguments(self, parser):
        parser.add_argument(
            "--parser", action="append", choices=sorted(REGISTRY), help="parser key (repeatable)"
        )

    def handle(self, *args, **options):
        for log in run_all(options["parser"]):
            style = self.style.SUCCESS if log.status == "success" else self.style.WARNING
            self.stdout.write(
                style(
                    f"{log.parser_key}: {log.get_status_display()} — "
                    f"found {log.items_found}, saved {log.items_saved}, errors {log.errors_count}"
                )
            )
            if log.message:
                self.stdout.write(log.message)
