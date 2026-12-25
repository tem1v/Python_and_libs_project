from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from catalog.models import PriceHistory, Product, Store
from catalog.services import merge_products
from catalog.similarity import find_similar, name_tokens, similarity
from favorites.models import Favorite


def make(category, store, name, unit, price, url):
    p = Product.objects.create(name=name, category=category, unit=unit)
    sp = p.offers.create(store=store, url=url, current_price=Decimal(price), last_updated=timezone.now())
    PriceHistory.objects.create(store_product=sp, price=Decimal(price), recorded_at=timezone.now())
    return p


@pytest.fixture
def two_stores(db):
    return Store.objects.create(name="Максидом", website="https://m.example"), Store.objects.create(
        name="Стройландия", website="https://s.example"
    )


def test_name_tokens_ignore_quantities_and_stopwords():
    assert name_tokens("Шпатлевка VETONIT LR+ для стен 20кг") == {"шпатлевка", "vetonit", "lr", "стен"}


def test_name_tokens_drop_dimensions_keep_model_numbers():
    assert name_tokens("Наливной пол FORMAN серый 33 20 кг") == {"наливной", "пол", "forman", "серый", "33"}
    assert name_tokens("аквапанель KNAUF 1200х900х12,5мм") == {"аквапанель", "knauf"}


def test_similarity():
    assert similarity("Шпатлевка VETONIT LR 20кг", "Шпатлевка полимерная Weber VETONIT LR финишная 20 кг") >= 0.5
    assert similarity("пол наливной FORMAN 33 морозостойкий финишный 20 кг", "Наливной пол FORMAN серый 33 20 кг") >= 0.5
    assert similarity("Шпатлевка VETONIT LR", "Краска фасадная белая") == 0


@pytest.mark.parametrize(
    "a, b",
    [
        ("шпатлевка цементная VETONIT VH белая 20кг", "Шпатлевка полимерная Weber VETONIT LR финишная белая 20 кг"),
        ("ровнитель FORMAN 35 финишный 20 кг", "Наливной пол FORMAN серый 33 20 кг"),
        ("шпатлевка цементная VETONIT VH белая 20кг", "Шпатлевка цементная BAUPROFFE фасадная финишная белая 20 кг"),
        ("аквапанель внутренняя KNAUF 1200x900x12,5мм", "Профиль строительный потолочный KNAUF 60х27х3000 мм"),
    ],
)
def test_different_models_or_brands_rejected(a, b):
    assert similarity(a, b) == 0


@pytest.mark.django_db
def test_find_similar_in_other_store(category, two_stores):
    m, s = two_stores
    a = make(category, m, "Шпатлевка цементная VETONIT VH белая 20кг", "20 кг", 927, "https://m.example/1")
    b = make(category, s, "Шпатлевка цементная Weber VETONIT VH белая 20 кг", "20 кг", 899, "https://s.example/1")
    make(category, s, "Шпатлевка цементная VETONIT VH белая 5 кг", "5 кг", 300, "https://s.example/2")  # другая фасовка
    make(category, m, "Шпатлевка цементная VETONIT VH серая 20кг", "20 кг", 800, "https://m.example/2")  # тот же магазин
    result = find_similar(a)
    assert [r.product for r in result] == [b]
    assert result[0].stores == ["Стройландия"] and result[0].price_per_unit == 44.95


@pytest.mark.django_db
def test_merge_products_moves_offers_history_and_favorites(category, two_stores, user):
    m, s = two_stores
    a = make(category, m, "Клей плиточный CM11 25кг", "25 кг", 700, "https://m.example/1")
    b = make(category, s, "Клей для плитки CM11 25 кг", "25 кг", 684, "https://s.example/1")
    Favorite.objects.create(user=user, product=a)
    Favorite.objects.create(user=user, product=b)  # duplicate after merge — must collapse
    assert merge_products(a, [b]) == 1
    a.refresh_from_db()
    assert a.is_verified and a.offers.count() == 2
    assert PriceHistory.objects.filter(store_product__product=a).count() == 2
    assert Favorite.objects.filter(user=user).count() == 1
    assert not Product.objects.filter(pk=b.pk).exists()


@pytest.mark.django_db
def test_merged_offer_stays_on_target_after_next_scrape(category, two_stores):
    from scraper.schemas import ParsedOffer
    from scraper.services import save_offer

    m, s = two_stores
    a = make(category, m, "Клей плиточный CM11 25кг", "25 кг", 700, "https://m.example/1")
    b = make(category, s, "Клей для плитки CM11 25 кг", "25 кг", 684, "https://s.example/1")
    merge_products(a, [b])
    save_offer(ParsedOffer(store="Стройландия", name="Клей для плитки CM11 25 кг", price=Decimal("650"),
                           url="https://s.example/1", unit="25 кг"), s)
    assert Product.objects.count() == 1
    assert a.offers.get(store=s).current_price == Decimal("650")


@pytest.mark.django_db
def test_product_page_shows_similar_and_staff_can_merge(client, staff, user, category, two_stores):
    m, s = two_stores
    a = make(category, m, "Грунтовка Ceresit CT17 10л", "10 л", 1100, "https://m.example/1")
    b = make(category, s, "Грунтовка глубокого проникновения Ceresit CT17 10 л", "10 л", 990, "https://s.example/1")
    client.force_login(user)
    html = client.get(a.get_absolute_url()).content.decode()
    assert "Похожие товары в других магазинах" in html and "дешевле" in html
    assert client.post(reverse("catalog:product_merge", args=[a.pk]), {"merge": [b.pk]}).status_code == 302
    assert Product.objects.filter(pk=b.pk).exists()  # обычный пользователь не может объединять
    client.force_login(staff)
    client.post(reverse("catalog:product_merge", args=[a.pk]), {"merge": [b.pk]})
    assert not Product.objects.filter(pk=b.pk).exists()
    assert a.offers.count() == 2


def test_articles_do_not_block_similarity():
    assert name_tokens("Ведро оцинкованное 9 л 39300-09") == {"оцинкованное"}
    assert name_tokens("Ведро оцинкованное 9 л 1001468989") == {"оцинкованное"}
    assert similarity("Ведро оцинкованное 9 л 39300-09", "Ведро оцинкованное 9 л 1001468989") == 1.0


def test_morphological_forms_match():
    a = "Ведро оцинкованное 9 л"
    b = "Ведро из оцинкованной стали 9 л"
    assert similarity(a, b) >= 0.34
    assert similarity("Грунтовка Ceresit CT17 10 л", "Грунтовки Ceresit CT17 10 л") >= 0.5


@pytest.mark.django_db
def test_find_similar_when_packaging_defaults_to_one_piece(category, two_stores):
    m, s = two_stores
    # ProductPageParser / MaxidomParser set "1 шт" when packaging is absent in the name
    a = make(category, m, "Ведро оцинкованное 9 л 39300-09", "1 шт", 350, "https://m.example/1")
    b = make(category, s, "Ведро из оцинкованной стали 9 л", "9 л", 299, "https://s.example/1")
    result = find_similar(a)
    assert [r.product for r in result] == [b]
