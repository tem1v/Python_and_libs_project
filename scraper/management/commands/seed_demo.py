"""Fill the DB with demo data: run demo parsers and backfill price history.

The generated history is synthetic and only meant for demonstrating charts,
so it is added ONLY to demo stores (parser key "demo_*"), never to real ones.
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from catalog.models import PriceHistory, StoreProduct
from scraper.runner import run_all


class Command(BaseCommand):
    help = "Load demo stores/products and generate synthetic price history"

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=60)
        parser.add_argument("--seed", type=int, default=42)

    @transaction.atomic
    def _backfill(self, days: int, rng: random.Random) -> int:
        now = timezone.now()
        created = 0
        # real stores must keep only real, scraped history
        for sp in StoreProduct.objects.filter(store__parser_key__startswith="demo_"):
            if sp.history.count() > 1:
                continue  # real history already exists
            price = float(sp.current_price)
            points = []
            for step in range(days, 0, -7):
                price = max(1.0, price * (1 + rng.uniform(-0.04, 0.04)))
                points.append(
                    PriceHistory(
                        store_product=sp,
                        price=Decimal(str(round(price, 2))),
                        recorded_at=now - timedelta(days=step),
                    )
                )
            PriceHistory.objects.bulk_create(points)
            created += len(points)
        return created

    def handle(self, *args, **options):
        for log in run_all(["demo_bs4", "demo_scrapy"]):
            self.stdout.write(f"{log.parser_key}: {log.get_status_display()} ({log.items_saved} saved)")
        n = self._backfill(options["days"], random.Random(options["seed"]))
        self.stdout.write(self.style.SUCCESS(f"Generated {n} synthetic history points"))
