from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from catalog.models import Category, PriceHistory, Product, StoreProduct
from favorites.models import Favorite


@pytest.mark.django_db
def test_default_categories_created_by_migration():
    slugs = set(Category.objects.values_list("slug", flat=True))
    assert {"cement", "bricks", "lumber", "insulation", "drywall", "roofing", "paint"} <= slugs


@pytest.mark.django_db
def test_relations(offers):
    product = offers[0].product
    assert product.offers.count() == 2
    assert PriceHistory.objects.filter(store_product__product=product).count() == 4


@pytest.mark.django_db
def test_price_is_decimal(offers):
    sp = StoreProduct.objects.get(pk=offers[0].pk)
    assert isinstance(sp.current_price, Decimal)


@pytest.mark.django_db
def test_unique_store_url(offers):
    with pytest.raises(IntegrityError), transaction.atomic():
        StoreProduct.objects.create(
            product=offers[0].product, store=offers[0].store, url=offers[0].url,
            current_price=1, last_updated=timezone.now(),
        )


@pytest.mark.django_db
def test_price_must_be_positive(product, stores):
    with pytest.raises(IntegrityError), transaction.atomic():
        StoreProduct.objects.create(
            product=product, store=stores[0], url="https://a.example/x",
            current_price=0, last_updated=timezone.now(),
        )


@pytest.mark.django_db
def test_favorite_unique(user, product):
    Favorite.objects.create(user=user, product=product)
    with pytest.raises(IntegrityError), transaction.atomic():
        Favorite.objects.create(user=user, product=product)


@pytest.mark.django_db
def test_product_match_key_ignores_case_and_packaging_format(category):
    p = Product.objects.create(name="Цемент  М500", manufacturer="ЦемЗавод", unit="мешок 50 кг", category=category)
    assert p.match_key == Product.build_match_key("цемент м500", "цемзавод", "50кг")


@pytest.mark.django_db
def test_cascade_delete(offers):
    offers[0].product.delete()
    assert StoreProduct.objects.count() == 0
    assert PriceHistory.objects.count() == 0
