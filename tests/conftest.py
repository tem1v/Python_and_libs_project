from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.utils import timezone

from catalog.models import Category, PriceHistory, Product, Store, StoreProduct


@pytest.fixture
def category(db):
    return Category.objects.get_or_create(slug="cement", defaults={"name": "Цемент и сухие смеси"})[0]


@pytest.fixture
def stores(db):
    return [
        Store.objects.create(name="Магазин А", website="https://a.example"),
        Store.objects.create(name="Магазин Б", website="https://b.example"),
    ]


@pytest.fixture
def product(category):
    return Product.objects.create(
        name="Цемент М500", category=category, manufacturer="ЦемЗавод", unit="мешок 50 кг"
    )


@pytest.fixture
def offers(product, stores):
    now = timezone.now()
    result = []
    for store, prices in zip(stores, [(500, 450), (480, 520)]):
        sp = StoreProduct.objects.create(
            product=product, store=store, url=f"{store.website}/p/1",
            current_price=Decimal(prices[1]), last_updated=now,
        )
        PriceHistory.objects.create(store_product=sp, price=Decimal(prices[0]), recorded_at=now - timedelta(days=10))
        PriceHistory.objects.create(store_product=sp, price=Decimal(prices[1]), recorded_at=now)
        result.append(sp)
    return result


@pytest.fixture
def user(db):
    return User.objects.create_user("ivan", "ivan@example.com", "Str0ng-pass-123")


@pytest.fixture
def staff(db):
    return User.objects.create_user("boss", "boss@example.com", "Str0ng-pass-123", is_staff=True)
