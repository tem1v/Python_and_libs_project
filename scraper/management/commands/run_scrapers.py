from django.core.management.base import BaseCommand

from django.core.management.base import CommandError

from scraper.link import LinkError, validate
from scraper.models import ScrapingLog
from scraper.parsers import REGISTRY
from scraper.runner import run_all, run_link


class Command(BaseCommand):
    help = "Run store parsers and save results to the database"

    def add_arguments(self, parser):
        parser.add_argument(
            "--parser", action="append", choices=sorted(REGISTRY), help="parser key (repeatable)"
        )
        parser.add_argument("--url", help="scrape one link: store category or any product page")

    def handle(self, *args, **options):
        if options["url"]:
            try:
                target = validate(options["url"])
            except LinkError as exc:
                raise CommandError(str(exc)) from exc
            self.stdout.write(f"{target.store_name}: {target.kind_display}")
            logs = [run_link(target, trigger=ScrapingLog.Trigger.COMMAND)]
        else:
            logs = run_all(options["parser"])
        for log in logs:
            style = self.style.SUCCESS if log.status == "success" else self.style.WARNING
            self.stdout.write(
                style(
                    f"{log.parser_key}: {log.get_status_display()} — "
                    f"found {log.items_found}, saved {log.items_saved}, errors {log.errors_count}"
                )
            )
            if log.message:
                self.stdout.write(log.message)
            if log.result_product:
                self.stdout.write(f"Товар: {log.result_product} (id={log.result_product_id})")
