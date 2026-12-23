from datetime import timedelta
from decimal import Decimal
from importlib import import_module

import pytest
from django.apps import apps
from django.core.management import call_command
from django.utils import timezone

from catalog.models import PriceHistory, Product, Store, StoreProduct
from scraper.models import ScrapingLog


def _offer(store, category, n):
    product = Product.objects.create(name=f"Товар {n}", category=category, unit="1 шт")
    sp = StoreProduct.objects.create(
        product=product, store=store, url=f"{store.website}/{n}", current_price=Decimal("100"), last_updated=timezone.now()
    )
    PriceHistory.objects.create(store_product=sp, price=Decimal("100"), recorded_at=timezone.now())
    return sp


@pytest.mark.django_db
def test_seed_demo_backfills_only_demo_stores(category):
    real = Store.objects.create(name="Реальный магазин", website="https://real.example", parser_key="maxidom")
    real_offer = _offer(real, category, 1)
    call_command("seed_demo", "--days", "21")
    assert real_offer.history.count() == 1  # untouched: only real data
    demo_offers = StoreProduct.objects.filter(store__parser_key__startswith="demo_")
    assert demo_offers.exists()
    assert all(o.history.count() > 1 for o in demo_offers)


@pytest.mark.django_db
def test_migration_removes_synthetic_history_of_real_stores(category):
    real = Store.objects.create(name="Реальный магазин", website="https://real.example", parser_key="maxidom")
    demo = Store.objects.create(name="Демо", website="https://demo.example", parser_key="demo_bs4")
    log = ScrapingLog.objects.create(parser_key="maxidom", store=real)
    real_offer, demo_offer = _offer(real, category, 1), _offer(demo, category, 2)
    old = log.started_at - timedelta(days=14)
    PriceHistory.objects.create(store_product=real_offer, price=Decimal("90"), recorded_at=old)  # synthetic
    PriceHistory.objects.create(store_product=demo_offer, price=Decimal("90"), recorded_at=old)  # demo: keep

    migration = import_module("scraper.migrations.0004_remove_synthetic_history")
    migration.remove_synthetic_history(apps, None)

    assert list(real_offer.history.values_list("price", flat=True)) == [Decimal("100.00")]
    assert demo_offer.history.count() == 2
