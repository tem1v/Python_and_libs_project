from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from catalog.models import PriceHistory, Product, StoreProduct
from scraper.models import ScrapingLog
from scraper.runner import run_all, run_parser
from scraper.schemas import ParsedOffer
from scraper.services import get_store, save_offer


def offer(price, url="https://a.example/p/1", name="Цемент М500", unit="мешок 50 кг", when=None):
    return ParsedOffer(
        store="Магазин А", name=name, price=Decimal(price), url=url,
        manufacturer="ЦемЗавод", unit=unit, collected_at=when or timezone.now(),
    )


@pytest.mark.django_db
def test_new_offer_creates_product_and_history():
    store = get_store("Магазин А", "https://a.example")
    res = save_offer(offer("450"), store)
    assert res.product_created and res.offer_created
    assert res.store_product.product.category.slug == "cement"
    assert PriceHistory.objects.count() == 1


@pytest.mark.django_db
def test_same_price_does_not_duplicate_history():
    store = get_store("Магазин А")
    save_offer(offer("450"), store)
    res = save_offer(offer("450"), store)
    assert not res.price_changed
    assert PriceHistory.objects.count() == 1


@pytest.mark.django_db
def test_price_update_appends_history():
    store = get_store("Магазин А")
    save_offer(offer("450", when=timezone.now() - timedelta(days=1)), store)
    res = save_offer(offer("470"), store)
    assert res.price_changed
    assert StoreProduct.objects.get().current_price == Decimal("470")
    assert list(PriceHistory.objects.order_by("recorded_at").values_list("price", flat=True)) == [450, 470]


@pytest.mark.django_db
def test_matching_across_stores():
    a, b = get_store("Магазин А"), get_store("Магазин Б")
    save_offer(offer("450"), a)
    res = save_offer(offer("460", url="https://b.example/9", name="цемент  м500", unit="50 кг"), b)
    assert not res.product_created
    assert Product.objects.count() == 1
    assert Product.objects.get().offers.count() == 2


@pytest.mark.django_db
def test_different_packaging_is_not_matched():
    store = get_store("Магазин А")
    save_offer(offer("450"), store)
    save_offer(offer("250", url="https://a.example/p/2", unit="мешок 25 кг"), store)
    assert Product.objects.count() == 2


@pytest.mark.django_db
def test_run_parser_logs_success_with_errors():
    log = run_parser("demo_bs4")
    assert log.status == ScrapingLog.Status.PARTIAL  # one broken item in fixture
    assert log.items_saved == 17 and log.errors_count == 1
    assert log.finished_at is not None
    assert StoreProduct.objects.count() == 17


@pytest.mark.django_db
def test_source_http_failure_is_logged(monkeypatch):
    from scraper.parsers import ScraperError
    from scraper.parsers.demo_bs4 import DemoBs4Parser

    def boom(self, url):
        raise ScraperError("site is down")

    monkeypatch.setattr(DemoBs4Parser, "fetch", boom)
    log = run_parser("demo_bs4")
    assert log.status == ScrapingLog.Status.FAILED
    assert "site is down" in log.message


@pytest.mark.django_db
def test_unknown_parser_failure_isolated():
    logs = run_all(["does_not_exist", "demo_bs4"])
    assert logs[0].status == ScrapingLog.Status.FAILED
    assert logs[1].items_saved == 17
