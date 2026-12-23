import pytest
from django.urls import reverse

from catalog.models import Category, Product


@pytest.mark.django_db
def test_home_page(client, offers):
    resp = client.get(reverse("catalog:home"))
    assert resp.status_code == 200
    assert "Цемент М500" in resp.content.decode()


@pytest.mark.django_db
def test_search(client, offers):
    resp = client.get(reverse("catalog:product_list"), {"q": "м500"})
    assert list(resp.context["products"]) == [offers[0].product]


@pytest.mark.django_db
def test_search_empty_result(client, offers):
    resp = client.get(reverse("catalog:product_list"), {"q": "черепица"})
    assert resp.status_code == 200
    assert list(resp.context["products"]) == []
    assert "Ничего не найдено" in resp.content.decode()


@pytest.mark.django_db
def test_filter_by_category(client, offers):
    lumber = Category.objects.get_or_create(slug="lumber", defaults={"name": "Пиломатериалы"})[0]
    brus = Product.objects.create(name="Брус 100x100", category=lumber, unit="1 шт")
    resp = client.get(reverse("catalog:product_list"), {"category": "lumber"})
    assert list(resp.context["products"]) == [brus]


@pytest.mark.django_db
def test_sort_by_price(client, offers, category):
    cheap = Product.objects.create(name="Цемент М400", category=category, unit="мешок 25 кг")
    cheap.offers.create(store=offers[0].store, url="https://a.example/p/2", current_price=100, last_updated=offers[0].last_updated)
    names = [p.name for p in client.get(reverse("catalog:product_list"), {"sort": "price"}).context["products"]]
    assert names == ["Цемент М400", "Цемент М500"]
    names = [p.name for p in client.get(reverse("catalog:product_list"), {"sort": "-price"}).context["products"]]
    assert names == ["Цемент М500", "Цемент М400"]


@pytest.mark.django_db
def test_product_detail_comparison(client, offers):
    resp = client.get(reverse("catalog:product_detail", args=[offers[0].product_id]))
    assert resp.status_code == 200
    summary = resp.context["summary"]
    assert summary["min"] == 450 and summary["max"] == 520 and summary["mean"] == 485
    assert resp.context["history_chart"]  # base64 png rendered
    assert resp.context["offers"][0].current_price == 450  # cheapest first


@pytest.mark.django_db
def test_history_csv(client, offers):
    resp = client.get(reverse("catalog:product_history_csv", args=[offers[0].product_id]))
    assert resp["Content-Type"].startswith("text/csv")
    assert len(resp.content.decode().strip().splitlines()) == 5  # header + 4 rows


@pytest.mark.django_db
def test_product_404(client):
    assert client.get(reverse("catalog:product_detail", args=[999])).status_code == 404


@pytest.mark.django_db
def test_search_by_words_in_any_order(client, category, stores):
    from django.utils import timezone

    a = Product.objects.create(name="Наливной пол FORMAN серый 33 20 кг", category=category, unit="20 кг")
    b = Product.objects.create(name="пол наливной FORMAN 33 морозостойкий 20 кг", category=category, unit="20 кг")
    Product.objects.create(name="Наливной пол VETONIT 4000", category=category, unit="20 кг")
    for p, store in ((a, stores[0]), (b, stores[1])):
        p.offers.create(store=store, url=f"{store.website}/{p.pk}", current_price=400, last_updated=timezone.now())
    for query in ("forman 33", "наливной пол forman", "ПОЛ   Наливной Forman"):
        found = set(client.get(reverse("catalog:product_list"), {"q": query}).context["products"])
        assert found == {a, b}, query


@pytest.mark.django_db
def test_unit_price_label_in_russian(client, offers):
    html = client.get(reverse("catalog:product_detail", args=[offers[0].product_id])).content.decode()
    assert "₽/кг" in html and "₽/kg" not in html
