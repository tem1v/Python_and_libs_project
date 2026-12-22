from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone

from catalog.models import Product, Store, StoreProduct
from estimate.models import ShoppingList, ShoppingListItem
from estimate.services import build_estimate


@pytest.mark.django_db
def test_build_estimate_two_stores_without_delivery(product, stores, offers):
    user = User.objects.create_user("u1", "u1@example.com", "pass-12345")
    lst = ShoppingList.get_active(user)
    ShoppingListItem.objects.create(shopping_list=lst, product=product, quantity=Decimal("2"))

    result = build_estimate(lst)
    assert len(result.rows) == 1
    row = result.rows[0]
    assert len(row.choices) == 2
    assert row.best.store == "Магазин А"
    assert row.best.total == Decimal("900.00")
    assert row.best.per_base == Decimal("9.00")
    assert result.one_store.total == Decimal("900.00")
    assert result.best_prices.total == Decimal("900.00")
    assert result.optimal.total == Decimal("900.00")
    assert result.savings == Decimal("0.00")


@pytest.mark.django_db
def test_build_estimate_accounts_for_delivery(product, stores, offers):
    a, b = stores
    a.delivery_cost = Decimal("500.00")
    a.save(update_fields=["delivery_cost"])
    user = User.objects.create_user("u2", "u2@example.com", "pass-12345")
    lst = ShoppingList.get_active(user)
    ShoppingListItem.objects.create(shopping_list=lst, product=product, quantity=Decimal("1"))

    result = build_estimate(lst)
    assert result.best_prices.total == Decimal("950.00")  # 450 + 500 delivery
    assert result.optimal.total == Decimal("520.00")      # 520, no delivery
    assert result.one_store.total == Decimal("520.00")
    assert result.optimal.stores == ["Магазин Б"]
    assert result.savings == Decimal("0.00")


@pytest.mark.django_db
def test_build_estimate_savings_when_splitting_is_cheaper(category, stores, user):
    """Two products: A is cheaper in store A, B in store B; delivery is free."""
    p1 = Product.objects.create(name="Цемент", category=category, unit="мешок 50 кг")
    p2 = Product.objects.create(name="Шпаклевка", category=category, unit="ведро 20 кг")
    now = timezone.now()
    for product, price_a, price_b in [(p1, Decimal("400"), Decimal("500")), (p2, Decimal("600"), Decimal("450"))]:
        StoreProduct.objects.create(product=product, store=stores[0], url=f"https://a.example/{product.pk}",
                                    current_price=price_a, last_updated=now)
        StoreProduct.objects.create(product=product, store=stores[1], url=f"https://b.example/{product.pk}",
                                    current_price=price_b, last_updated=now)
    lst = ShoppingList.get_active(user)
    ShoppingListItem.objects.create(shopping_list=lst, product=p1, quantity=Decimal("1"))
    ShoppingListItem.objects.create(shopping_list=lst, product=p2, quantity=Decimal("1"))

    result = build_estimate(lst)
    assert result.one_store.total == Decimal("950.00")
    assert result.best_prices.total == Decimal("850.00")
    assert result.optimal.total == Decimal("850.00")
    assert result.savings == Decimal("100.00")
    assert result.savings_pct == 10.53


@pytest.mark.django_db
def test_out_of_stock_and_missing_offers(category, stores, product, offers, user):
    offers[0].in_stock = False
    offers[0].save(update_fields=["in_stock"])
    orphan = Product.objects.create(name="Нет предложений", category=category, unit="шт")
    lst = ShoppingList.get_active(user)
    ShoppingListItem.objects.create(shopping_list=lst, product=product, quantity=Decimal("1"))
    ShoppingListItem.objects.create(shopping_list=lst, product=orphan, quantity=Decimal("1"))

    result = build_estimate(lst)
    assert [c.store for c in result.rows[0].choices] == ["Магазин Б"]
    assert result.rows[1].choices == []
    assert any("Нет предложений" in w for w in result.warnings)
    assert len(result.best_prices.missing) == 1


@pytest.mark.django_db
def test_fixed_store_restricts_choices(product, stores, offers, user):
    lst = ShoppingList.get_active(user)
    ShoppingListItem.objects.create(
        shopping_list=lst, product=product, quantity=Decimal("3"), fixed_store=stores[1]
    )
    result = build_estimate(lst)
    assert len(result.rows[0].choices) == 1
    assert result.rows[0].best.store == "Магазин Б"
    assert result.rows[0].best.total == Decimal("1560.00")
    # the switcher still lists every store with an in-stock offer
    assert result.rows[0].available_stores == [(stores[0].pk, "Магазин А"), (stores[1].pk, "Магазин Б")]


@pytest.mark.django_db
def test_fixed_store_can_be_switched_to_another_store(client, product, offers, stores, user):
    lst = ShoppingList.get_active(user)
    item = ShoppingListItem.objects.create(
        shopping_list=lst, product=product, quantity=Decimal("3"), fixed_store=stores[0]
    )
    client.force_login(user)
    html = client.get(reverse("estimate:list")).content.decode()
    assert f'<option value="{stores[0].pk}" selected>Магазин А</option>' in html
    assert f'<option value="{stores[1].pk}" >Магазин Б</option>' in html

    resp = client.post(
        reverse("estimate:update", args=[item.pk]),
        {"quantity": "3", "fixed_store": str(stores[1].pk)},
    )
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.fixed_store_id == stores[1].pk
    result = build_estimate(lst)
    assert result.rows[0].best.store == "Магазин Б"
    assert result.rows[0].best.total == Decimal("1560.00")


@pytest.mark.django_db
def test_estimate_views_crud_and_csv(client, product, offers, user):
    url = reverse("estimate:list")
    assert client.get(url).status_code == 302  # login required

    client.force_login(user)
    assert client.get(url).status_code == 200
    assert client.post(reverse("estimate:add"), {"product_id": product.pk, "quantity": "2"}).status_code == 302
    item = ShoppingListItem.objects.get(shopping_list__user=user)
    assert item.quantity == Decimal("2.000")

    # adding the same product increases quantity
    client.post(reverse("estimate:add"), {"product_id": product.pk, "quantity": "3"})
    item.refresh_from_db()
    assert item.quantity == Decimal("5.000")

    resp = client.get(url)
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "2250,00" in html  # quantity 5 * 450 = 2250, ru locale uses a comma
    assert 'value="5.000"' in html  # HTML number input must use a dot

    resp = client.get(reverse("estimate:csv"))
    assert resp.status_code == 200
    assert "text/csv" in resp["Content-Type"]
    assert "2250.00" in resp.content.decode("utf-8-sig")

    client.post(reverse("estimate:update", args=[item.pk]), {"quantity": "1"})
    item.refresh_from_db()
    assert item.quantity == Decimal("1.000")

    client.post(reverse("estimate:save"))
    archived = ShoppingList.objects.get(user=user, is_archived=True)
    assert archived.saved_total == Decimal("450.00")
    assert client.get(archived.get_absolute_url()).status_code == 200
    assert client.get(url).status_code == 200  # a new active list was created

    client.post(reverse("estimate:remove", args=[item.pk]))
    client.post(reverse("estimate:clear"))
    assert not ShoppingListItem.objects.filter(shopping_list__user=user, shopping_list__is_archived=False).exists()


@pytest.mark.django_db
def test_cannot_edit_other_users_estimate(client, product, offers, user):
    other = User.objects.create_user("other", "other@example.com", "pass-12345")
    lst = ShoppingList.get_active(user)
    item = ShoppingListItem.objects.create(shopping_list=lst, product=product, quantity=Decimal("1"))

    client.force_login(other)
    assert client.get(reverse("estimate:detail", args=[lst.pk])).status_code == 404
    assert client.get(reverse("estimate:csv_detail", args=[lst.pk])).status_code == 404
    assert client.post(reverse("estimate:update", args=[item.pk]), {"quantity": "9"}).status_code == 404
    item.refresh_from_db()
    assert item.quantity == Decimal("1.000")


@pytest.mark.django_db
def test_archived_estimate_csv_and_pdf(client, product, offers, user):
    lst = ShoppingList.get_active(user)
    ShoppingListItem.objects.create(shopping_list=lst, product=product, quantity=Decimal("3"))
    client.force_login(user)
    client.post(reverse("estimate:save"))
    archived = ShoppingList.objects.get(user=user, is_archived=True)

    # detail page offers both CSV and PDF downloads (no print dialog / scrollbars)
    detail = client.get(archived.get_absolute_url())
    assert detail.status_code == 200
    html = detail.content.decode()
    assert reverse("estimate:csv_detail", args=[archived.pk]) in html
    assert reverse("estimate:pdf_detail", args=[archived.pk]) in html
    assert "Скачать CSV" in html
    assert "Скачать PDF" in html
    assert "Сравнение вариантов закупки" in html
    assert "window.print()" not in html

    csv_resp = client.get(reverse("estimate:csv_detail", args=[archived.pk]))
    assert csv_resp.status_code == 200
    assert f'filename="estimate-{archived.pk}.csv"' in csv_resp["Content-Disposition"]
    text = csv_resp.content.decode("utf-8-sig")
    assert "Итог при сохранении, ₽" in text
    assert "1350.00" in text  # 3 * 450
    assert "По лучшим ценам" in text

    pdf_resp = client.get(reverse("estimate:pdf_detail", args=[archived.pk]))
    assert pdf_resp.status_code == 200
    assert "application/pdf" in pdf_resp["Content-Type"]
    assert f'filename="estimate-{archived.pk}.pdf"' in pdf_resp["Content-Disposition"]
    assert pdf_resp.content.startswith(b"%PDF-")
    assert len(pdf_resp.content) > 1000

    # active (non-archived) list must not be downloadable via *_detail endpoints
    active = ShoppingList.get_active(user)
    assert client.get(reverse("estimate:csv_detail", args=[active.pk])).status_code == 404
    assert client.get(reverse("estimate:pdf_detail", args=[active.pk])).status_code == 404

    client.logout()
    assert client.get(reverse("estimate:csv_detail", args=[archived.pk])).status_code == 302
    assert client.get(reverse("estimate:pdf_detail", args=[archived.pk])).status_code == 302


@pytest.mark.django_db
def test_estimate_pdf_active_and_access_control(client, product, offers, user):
    lst = ShoppingList.get_active(user)
    ShoppingListItem.objects.create(shopping_list=lst, product=product, quantity=Decimal("2"))
    client.force_login(user)

    page = client.get(reverse("estimate:list"))
    assert page.status_code == 200
    assert reverse("estimate:pdf") in page.content.decode()
    assert "Скачать PDF" in page.content.decode()
    assert "window.print()" not in page.content.decode()

    pdf_resp = client.get(reverse("estimate:pdf"))
    assert pdf_resp.status_code == 200
    assert "application/pdf" in pdf_resp["Content-Type"]
    assert 'filename="estimate.pdf"' in pdf_resp["Content-Disposition"]
    assert pdf_resp.content.startswith(b"%PDF-")

    # empty estimate still produces a valid PDF
    lst.items.all().delete()
    empty = client.get(reverse("estimate:pdf"))
    assert empty.status_code == 200
    assert empty.content.startswith(b"%PDF-")

    # another user cannot download somebody else's archived PDF
    archived = ShoppingList.objects.create(user=user, name="Чужая смета", is_archived=True)
    other = User.objects.create_user(username="other_pdf", password="pass")
    client.force_login(other)
    assert client.get(reverse("estimate:pdf_detail", args=[archived.pk])).status_code == 404


@pytest.mark.django_db
def test_estimate_row_autosaves_without_confirmation(client, product, offers, user):
    lst = ShoppingList.get_active(user)
    ShoppingListItem.objects.create(shopping_list=lst, product=product, quantity=Decimal("2"))
    client.force_login(user)
    html = client.get(reverse("estimate:list")).content.decode()
    assert 'data-autosave' in html
    assert 'form.requestSubmit' in html
    assert 'Изменения сохраняются автоматически' in html
    assert html.count('title="Пересчитать"') == 1  # only the no-JS fallback inside <noscript>
    assert '<noscript><button class="btn btn-sm btn-outline-primary" title="Пересчитать">✓</button></noscript>' in html


@pytest.mark.django_db
def test_estimate_add_buttons_in_catalog(client, product, offers, user):
    client.force_login(user)
    for url in (reverse("catalog:product_list"), product.get_absolute_url()):
        resp = client.get(url)
        assert resp.status_code == 200
        assert reverse("estimate:add") in resp.content.decode()
        assert "В смету" in resp.content.decode()
