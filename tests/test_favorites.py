import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from favorites.models import Favorite


@pytest.mark.django_db
def test_add_and_remove(client, user, product):
    client.force_login(user)
    client.post(reverse("favorites:add", args=[product.pk]))
    client.post(reverse("favorites:add", args=[product.pk]))  # idempotent
    assert Favorite.objects.filter(user=user).count() == 1
    client.post(reverse("favorites:remove", args=[product.pk]))
    assert not Favorite.objects.exists()


@pytest.mark.django_db
def test_anonymous_cannot_add(client, product):
    resp = client.post(reverse("favorites:add", args=[product.pk]))
    assert resp.status_code == 302 and not Favorite.objects.exists()


@pytest.mark.django_db
def test_get_not_allowed(client, user, product):
    client.force_login(user)
    assert client.get(reverse("favorites:add", args=[product.pk])).status_code == 405


@pytest.mark.django_db
def test_list_shows_only_own(client, user, product):
    other = User.objects.create_user("other", "o@example.com", "x")
    Favorite.objects.create(user=other, product=product)
    client.force_login(user)
    resp = client.get(reverse("favorites:list"))
    assert list(resp.context["favorites"]) == []


@pytest.mark.django_db
def test_cannot_remove_foreign_favorite(client, user, product):
    other = User.objects.create_user("other", "o@example.com", "x")
    Favorite.objects.create(user=other, product=product)
    client.force_login(user)
    client.post(reverse("favorites:remove", args=[product.pk]))
    assert Favorite.objects.filter(user=other).exists()
