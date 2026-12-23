from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from catalog.models import Product


def product(category, store, name, unit, price, n):
    p = Product.objects.create(name=name, category=category, unit=unit)
    p.offers.create(store=store, url=f"https://a.example/{n}", current_price=Decimal(price), last_updated=timezone.now())
    return p


@pytest.mark.django_db
def test_pack_filled_on_save(category):
    p = Product.objects.create(name="Цемент", category=category, unit="мешок 25 кг")
    assert (p.pack_quantity, p.pack_unit, p.pack_unit_label) == (Decimal("25"), "kg", "кг")
    p.unit = "ведро 500 г"
    p.save(update_fields=["unit"])
    p.refresh_from_db()
    assert (p.pack_quantity, p.pack_unit) == (Decimal("0.500"), "kg")
    assert Product.objects.create(name="Без фасовки", category=category, unit="").pack_quantity is None


@pytest.mark.django_db
def test_sort_by_unit_price(client, category, stores):
    big = product(category, stores[0], "Смесь 50 кг", "50 кг", 600, 1)     # 12 ₽/кг
    small = product(category, stores[0], "Смесь 20 кг", "20 кг", 300, 2)   # 15 ₽/кг
    unknown = product(category, stores[0], "Смесь", "", 100, 3)            # нет фасовки — в конце
    by_price = list(client.get(reverse("catalog:product_list"), {"sort": "price"}).context["products"])
    assert by_price[:2] == [unknown, small]
    resp = client.get(reverse("catalog:product_list"), {"sort": "unit_price"})
    items = list(resp.context["products"])
    assert items == [big, small, unknown]
    assert items[0].unit_price == Decimal("12.00")
    assert "12,00 ₽/кг" in resp.content.decode()


@pytest.mark.django_db
def test_filter_by_pack_unit(client, category, stores):
    kg = product(category, stores[0], "Смесь 25 кг", "25 кг", 300, 1)
    product(category, stores[0], "Краска 10 л", "10 л", 2000, 2)
    resp = client.get(reverse("catalog:product_list"), {"pack": "kg"})
    assert list(resp.context["products"]) == [kg]
    assert list(client.get(reverse("catalog:product_list"), {"pack": "bogus"}).context["products"]).__len__() == 2
