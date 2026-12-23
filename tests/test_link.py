from unittest import mock

import pytest
from django.core.management import call_command
from django.urls import reverse

from catalog.models import Store
from scraper import link
from scraper.link import LinkError, classify
from scraper.models import ScrapingLog
from scraper.parsers.base import BaseParser
from scraper.parsers.product_page import extract_product
from scraper.runner import run_link

JSONLD_PAGE = """<html><head><script type="application/ld+json">
{"@context":"https://schema.org","@graph":[{"@type":"BreadcrumbList"},
 {"@type":"Product","name":"Наливной пол ВОЛМА Нивелир серый 25 кг","brand":{"@type":"Brand","name":"ВОЛМА"},
  "offers":[{"@type":"Offer","price":"555.00000000","priceCurrency":"RUB","availability":"https://schema.org/InStock"}]}]}
</script></head><body><h1>Наливной пол</h1></body></html>"""

MICRODATA_PAGE = """<div itemscope itemtype="http://schema.org/Product">
  <h1><span itemprop="name">шпатлевка цементная VETONIT VH белая 20кг</span></h1></div>
<div itemprop="offers" itemscope itemtype="http://schema.org/Offer">
  <div style="display:none" itemprop="price">927</div>
  <link itemprop="availability" href="http://schema.org/OutOfStock"/></div>"""

OG_PAGE = """<meta property="og:title" content="Краска фасадная 9 л">
<meta property="product:price:amount" content="2490">"""


# --- classify -------------------------------------------------------------
@pytest.mark.parametrize(
    "url, kind, store, parser_key",
    [
        ("https://www.maxidom.ru/catalog/kirpich/", "category", "Максидом", "maxidom"),
        ("maxidom.ru/catalog/kirpich/1001194485/", "product", "Максидом", None),
        ("https://stroylandiya.ru/catalog/sukhie-smesi/nalivnoi-pol/", "category", "Стройландия", "stroylandia"),
        ("https://stroylandiya.ru/products/nalivnoy-pol-25-kg/", "product", "Стройландия", None),
        ("https://www.petrovich.ru/product/123/", "product", "petrovich.ru", None),
    ],
)
def test_classify(url, kind, store, parser_key):
    target = classify(url)
    assert (target.kind, target.store_name, target.parser_key) == (kind, store, parser_key)
    assert target.url.startswith("https://")


@pytest.mark.parametrize(
    "url, message",
    [
        ("", "Вставьте ссылку"),
        ("ftp://maxidom.ru/x", "не похоже"),
        ("просто текст", "не похоже"),
        ("https://stroylandiya.ru/catalog/kraski/?PAGEN_1=2", "параметры"),
        ("https://www.maxidom.ru/personal/", "не раздел"),
    ],
)
def test_classify_errors(url, message):
    with pytest.raises(LinkError, match=message):
        classify(url)


# --- robots.txt -----------------------------------------------------------
def _robots(status=200, text=""):
    return mock.Mock(status_code=status, text=text)


def test_robots_disallow():
    with mock.patch("scraper.link.requests.get", return_value=_robots(text="User-agent: *\nDisallow: /search/")):
        with pytest.raises(LinkError, match="robots.txt"):
            link.check_robots("https://www.maxidom.ru/search/?q=x")
        link.check_robots("https://www.maxidom.ru/catalog/kirpich/")  # allowed


def test_robots_missing_allows_and_forbidden_blocks():
    with mock.patch("scraper.link.requests.get", return_value=_robots(404)):
        link.check_robots("https://shop.example/p/1")
    with mock.patch("scraper.link.requests.get", return_value=_robots(403)):
        with pytest.raises(LinkError):
            link.check_robots("https://shop.example/p/1")


# --- universal product page parser ---------------------------------------
def test_extract_jsonld():
    data = extract_product(JSONLD_PAGE)
    assert data["name"].startswith("Наливной пол ВОЛМА") and data["price"] == "555.00000000"
    assert data["manufacturer"] == "ВОЛМА" and data["in_stock"]


def test_extract_microdata():
    data = extract_product(MICRODATA_PAGE)
    assert data["name"] == "шпатлевка цементная VETONIT VH белая 20кг"
    assert data["price"] == "927" and data["in_stock"] is False


def test_extract_opengraph_and_nothing():
    assert extract_product(OG_PAGE)["price"] == "2490"
    assert extract_product("<html><h1>Блог</h1></html>") is None


# --- end-to-end -----------------------------------------------------------
@pytest.mark.django_db
def test_product_link_from_any_store(monkeypatch):
    monkeypatch.setattr(BaseParser, "fetch", lambda self, url: JSONLD_PAGE)
    log = run_link(classify("https://shop.example/product/volma-25"))
    assert log.status == ScrapingLog.Status.SUCCESS and log.trigger == ScrapingLog.Trigger.MANUAL
    product = log.result_product
    assert product.unit == "25 кг" and product.manufacturer == "ВОЛМА"
    offer = product.offers.get()
    assert offer.store.name == "shop.example" and str(offer.current_price) == "555.00"
    assert log.source_url == "https://shop.example/product/volma-25"


@pytest.mark.django_db
def test_product_link_of_known_store_keeps_parser_key(monkeypatch):
    Store.objects.create(name="Максидом", website="https://www.maxidom.ru", parser_key="maxidom")
    monkeypatch.setattr(BaseParser, "fetch", lambda self, url: MICRODATA_PAGE)
    log = run_link(classify("https://www.maxidom.ru/catalog/shpatlevki/1001194485/"))
    assert log.result_product.offers.get().store.parser_key == "maxidom"


@pytest.mark.django_db
def test_page_without_product_is_logged(monkeypatch):
    monkeypatch.setattr(BaseParser, "fetch", lambda self, url: "<html><h1>Новости</h1></html>")
    log = run_link(classify("https://shop.example/news/1"))
    assert log.status == ScrapingLog.Status.PARTIAL and "нет данных о товаре" in log.message


@pytest.mark.django_db
def test_category_link_uses_pasted_url(monkeypatch):
    seen = []

    def fake_fetch(self, url):
        seen.append(url)
        return ""

    monkeypatch.setattr(BaseParser, "fetch", fake_fetch)
    log = run_link(classify("https://www.maxidom.ru/catalog/kirpich/"))
    assert seen == ["https://www.maxidom.ru/catalog/kirpich/"]
    assert log.parser_key == "maxidom"


# --- view & command -------------------------------------------------------
@pytest.mark.django_db
def test_view_staff_only(client, user):
    client.force_login(user)
    with mock.patch("scraper.runner.start_link_in_background") as start:
        client.post(reverse("scraper:run_link"), {"url": "https://shop.example/p/1"})
    start.assert_not_called()


@pytest.mark.django_db
def test_view_bad_link_shows_error(client, staff):
    client.force_login(staff)
    resp = client.post(reverse("scraper:run_link"), {"url": "просто текст"}, follow=True)
    assert "Не получится собрать" in resp.content.decode()


@pytest.mark.django_db
def test_view_starts_background_job(client, staff):
    client.force_login(staff)
    with mock.patch("scraper.link.check_robots"), mock.patch(
        "scraper.runner.start_link_in_background", return_value=True
    ) as start:
        resp = client.post(reverse("scraper:run_link"), {"url": "https://stroylandiya.ru/catalog/kraski/"}, follow=True)
    assert start.call_args.args[0].parser_key == "stroylandia"
    assert "Собираю раздел каталога — Стройландия" in resp.content.decode()


@pytest.mark.django_db
def test_command_with_url(monkeypatch):
    monkeypatch.setattr(BaseParser, "fetch", lambda self, url: JSONLD_PAGE)
    with mock.patch("scraper.link.check_robots"):
        call_command("run_scrapers", "--url", "https://shop.example/p/1")
    assert ScrapingLog.objects.get().trigger == ScrapingLog.Trigger.COMMAND


META_PAGE = """<nav><ul><li><a href="/">Каталог</a><meta itemprop="name" content="Каталог"></li></ul></nav>
<div itemscope itemtype="https://schema.org/Product">
  <meta itemprop="name" content="DOMINANTA SmartWood Primer 0,9л">
  <meta itemprop="brand" content="DOMINANTA">
  <div itemprop="offers" itemscope itemtype="https://schema.org/Offer">
    <meta itemprop="price" content="1290"><link itemprop="availability" href="https://schema.org/InStock">
  </div>
</div>"""

GROUP_PAGE = """<script type="application/ld+json">{"@type":"ProductGroup","name":"Эмаль ПФ-115 белая 2,7 кг",
"brand":{"@type":"Brand","name":"Лакра"},"hasVariant":[{"@type":"Product","offers":{"@type":"Offer","price":"890"}}]}</script>"""


def test_extract_meta_content_microdata():
    data = extract_product(META_PAGE)
    assert data["name"] == "DOMINANTA SmartWood Primer 0,9л"  # not the menu's «Каталог»
    assert data["price"] == "1290" and data["manufacturer"] == "DOMINANTA" and data["in_stock"]


def test_extract_jsonld_product_group():
    data = extract_product(GROUP_PAGE)
    assert data["price"] == "890" and data["manufacturer"] == "Лакра"


def test_classify_mirkrasok():
    assert classify("https://www.mirkrasok.ru/catalog/gruntovki/").parser_key == "mirkrasok"
    assert classify("https://www.mirkrasok.ru/product/dominanta/sku_360000/").kind == "product"
