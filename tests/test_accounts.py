import pytest
from django.contrib.auth.models import User
from django.urls import reverse

PASSWORD = "Str0ng-pass-123"


@pytest.mark.django_db
def test_signup_success(client):
    resp = client.post(
        reverse("accounts:signup"),
        {"username": "petr", "email": "petr@example.com", "password1": PASSWORD, "password2": PASSWORD},
    )
    assert resp.status_code == 302
    user = User.objects.get(username="petr")
    assert user.check_password(PASSWORD)
    assert user.password != PASSWORD  # hashed


@pytest.mark.django_db
def test_signup_duplicate_username_and_email(client, user):
    resp = client.post(
        reverse("accounts:signup"),
        {"username": "ivan", "email": "IVAN@example.com", "password1": PASSWORD, "password2": PASSWORD},
    )
    assert resp.status_code == 200
    form = resp.context["form"]
    assert "username" in form.errors
    assert "email" in form.errors


@pytest.mark.django_db
def test_login_wrong_password(client, user):
    resp = client.post(reverse("accounts:login"), {"username": "ivan", "password": "nope"})
    assert resp.status_code == 200
    assert not resp.wsgi_request.user.is_authenticated


@pytest.mark.django_db
def test_login_and_logout(client, user):
    resp = client.post(reverse("accounts:login"), {"username": "ivan", "password": PASSWORD})
    assert resp.status_code == 302
    resp = client.post(reverse("accounts:logout"))
    assert resp.status_code == 302
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_profile_requires_login(client):
    resp = client.get(reverse("accounts:profile"))
    assert resp.status_code == 302
    assert reverse("accounts:login") in resp.url
