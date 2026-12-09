from unittest import mock

import pytest
from django.urls import reverse


@pytest.mark.django_db
@pytest.mark.parametrize("url", ["/scraper/logs/", "/admin/"])
def test_user_has_no_admin_access(client, user, url):
    client.force_login(user)
    resp = client.get(url)
    assert resp.status_code == 302 and "login" in resp.url


@pytest.mark.django_db
def test_staff_sees_logs(client, staff):
    client.force_login(staff)
    assert client.get(reverse("scraper:logs")).status_code == 200


@pytest.mark.django_db
def test_user_cannot_start_scraping(client, user):
    client.force_login(user)
    with mock.patch("scraper.runner.start_in_background") as start:
        client.post(reverse("scraper:run"))
    start.assert_not_called()


@pytest.mark.django_db
def test_staff_starts_scraping_in_background(client, staff):
    client.force_login(staff)
    with mock.patch("scraper.runner.start_in_background", return_value=True) as start:
        resp = client.post(reverse("scraper:run"), {"parser": ["demo_bs4"]})
    start.assert_called_once_with(["demo_bs4"])
    assert resp.status_code == 302


@pytest.mark.django_db
def test_public_pages_open_for_anonymous(client):
    for name in ("catalog:home", "catalog:product_list", "analytics:dashboard"):
        assert client.get(reverse(name)).status_code == 200
