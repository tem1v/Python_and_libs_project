import pytest
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from analytics import services
from catalog.models import Category, PriceHistory, Product, Store, StoreProduct


@pytest.mark.django_db
def test_home_shows_stats_and_latest(client, offers):
    resp = client.get(reverse("catalog:home"))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "BuildPrice Monitor" in html
    assert "товаров" in html
    assert "предложений" in html
    assert resp.context["stats"]["products"] == 1
    assert resp.context["stats"]["offers"] == 2


@pytest.mark.django_db
def test_catalog_paginates(client, category, stores):
    now = timezone.now()
    for i in range(15):
        p = Product.objects.create(name=f"Товар {i:02d}", category=category, unit="шт")
        StoreProduct.objects.create(
            product=p, store=stores[0], url=f"https://a.example/p/{i}",
            current_price=Decimal("100.00") + i, last_updated=now,
        )
    resp = client.get(reverse("catalog:product_list"))
    assert resp.status_code == 200
    assert resp.context["page_obj"].paginator.num_pages == 2
    assert resp.context["total"] == 15
    assert len(list(resp.context["products"])) == 12

    resp2 = client.get(reverse("catalog:product_list"), {"page": 2})
    assert resp2.status_code == 200
    assert len(list(resp2.context["products"])) == 3


@pytest.mark.django_db
def test_catalog_filters_and_querystring(client, offers):
    resp = client.get(reverse("catalog:product_list"), {"q": "цемент", "sort": "price"})
    assert resp.status_code == 200
    assert resp.context["q"] == "цемент"
    assert "q=" in resp.context["querystring"]


@pytest.mark.django_db
def test_product_detail_has_comparison_context(client, offers):
    resp = client.get(reverse("catalog:product_detail", args=[offers[0].product_id]))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "Сравнение предложений" in html
    assert "лучшая цена" in html
    assert "История цен" in html
    assert "Экспорт CSV" in html
    # best offer is first
    assert resp.context["offers"][0].current_price == resp.context["summary"]["min"]


@pytest.mark.django_db
def test_product_detail_period_filter(client, offers):
    resp = client.get(reverse("catalog:product_detail", args=[offers[0].product_id]), {"days": 7})
    assert resp.status_code == 200
    assert resp.context["days"] == 7


@pytest.mark.django_db
def test_product_detail_invalid_days_falls_back(client, offers):
    resp = client.get(reverse("catalog:product_detail", args=[offers[0].product_id]), {"days": "bad"})
    assert resp.status_code == 200
    assert resp.context["days"] == 30


@pytest.mark.django_db
def test_favorites_page_renders(client, user, product):
    client.force_login(user)
    resp = client.get(reverse("favorites:list"))
    assert resp.status_code == 200
    assert "Избранное" in resp.content.decode()


@pytest.mark.django_db
def test_profile_page_shows_user(client, user):
    client.force_login(user)
    resp = client.get(reverse("accounts:profile"))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert user.username in html
    assert "Личный кабинет" in html


@pytest.mark.django_db
def test_login_and_signup_pages_render(client):
    login_resp = client.get(reverse("accounts:login"))
    signup_resp = client.get(reverse("accounts:signup"))
    assert login_resp.status_code == 200
    assert signup_resp.status_code == 200
    assert "Вход" in login_resp.content.decode()
    assert "Регистрация" in signup_resp.content.decode()


@pytest.mark.django_db
def test_dashboard_has_summary(client, offers):
    resp = client.get(reverse("analytics:dashboard"))
    assert resp.status_code == 200
    summary = resp.context["summary"]
    assert summary["offers"] == 2
    assert summary["products"] == 1
    assert summary["stores"] == 2
    assert "Средняя цена" in resp.content.decode()


def test_price_per_unit():
    assert services.price_per_unit(500, 50) == 10.0
    assert services.price_per_unit(199.99, 1) == 199.99
    assert services.price_per_unit(100, 0) is None
    assert services.price_per_unit(None, 10) is None


def test_dashboard_summary_empty():
    import pandas as pd
    assert services.dashboard_summary(pd.DataFrame())["offers"] == 0
