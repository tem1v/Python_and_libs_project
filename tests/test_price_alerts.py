from decimal import Decimal

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse

from favorites.models import Favorite
from favorites.notifications import notify_price_drops


@pytest.mark.django_db
def test_add_remembers_price(client, user, offers):
    client.force_login(user)
    client.post(reverse("favorites:add", args=[offers[0].product_id]))
    fav = Favorite.objects.get()
    assert fav.price_at_add == Decimal("450") and fav.last_notified_price == Decimal("450")


@pytest.mark.django_db
def test_drop_sends_one_email_and_updates_baseline(client, user, offers):
    client.force_login(user)
    client.post(reverse("favorites:add", args=[offers[0].product_id]))
    offers[0].current_price = Decimal("400")
    offers[0].save()
    assert notify_price_drops() == 1
    assert len(mail.outbox) == 1
    body = mail.outbox[0].body
    assert "450" in body and "400" in body and "-11.11%" in body
    assert mail.outbox[0].to == ["ivan@example.com"]
    assert notify_price_drops() == 0  # no repeat for the same price


@pytest.mark.django_db
def test_rise_or_small_drop_no_email(user, offers):
    Favorite.objects.create(user=user, product=offers[0].product, last_notified_price=Decimal("450"))
    offers[0].current_price = Decimal("448")  # -0.44% < threshold 1%
    offers[0].save()
    assert notify_price_drops() == 0
    offers[0].current_price = Decimal("500")
    offers[0].save()
    assert notify_price_drops() == 0 and not mail.outbox


@pytest.mark.django_db
def test_favorites_page_shows_change(client, user, offers):
    client.force_login(user)
    client.post(reverse("favorites:add", args=[offers[0].product_id]))
    offers[0].current_price = Decimal("405")
    offers[0].save()
    html = client.get(reverse("favorites:list")).content.decode()
    assert "↓ -10,0%" in html  # русский формат числа
    assert "Цена снизилась" in html


@pytest.mark.django_db
def test_command(user, offers):
    Favorite.objects.create(user=user, product=offers[0].product, last_notified_price=Decimal("500"))
    call_command("notify_price_drops")
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_scheduler_sends_alerts_after_run(settings, user, offers):
    settings.SCRAPER_ENABLED_PARSERS = ["demo_bs4"]
    Favorite.objects.create(user=user, product=offers[0].product, last_notified_price=Decimal("999"))
    call_command("run_scheduler", "--once")
    assert len(mail.outbox) == 1
