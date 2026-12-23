from decimal import Decimal
from unittest import mock

import pytest
import requests

from scraper.parsers import REGISTRY, ScraperError, get_parser
from scraper.parsers.base import BaseParser
from scraper.parsers.demo_bs4 import DemoBs4Parser
from scraper.schemas import ParsedOffer, ValidationError, clean_price

HTML = """
<div class="product-card" data-brand="Бренд">
  <a class="product-card__title" href="/catalog/1">Цемент М500</a>
  <span class="product-card__unit">мешок 50 кг</span>
  <span class="product-card__price">1 234,50 ₽</span>
</div>
<div class="product-card"><span class="product-card__price">100 ₽</span></div>
<div class="product-card"><a class="product-card__title" href="/2">Без цены</a></div>
"""


@pytest.mark.parametrize(
    "raw, expected",
    [("1 234,50 ₽", "1234.50"), ("590 руб.", "590.00"), ("1.234,5", "1234.50"), (99.9, "99.90"), ("1 099", "1099.00")],
)
def test_clean_price(raw, expected):
    assert clean_price(raw) == Decimal(expected)


@pytest.mark.parametrize("raw", [None, "", "цена по запросу", "-5", "0"])
def test_clean_price_invalid(raw):
    with pytest.raises(ValidationError):
        clean_price(raw)


def test_bs4_extracts_name_and_price(settings):
    parser = DemoBs4Parser()
    items = parser.parse(HTML, "https://x")
    assert items[0]["name"] == "Цемент М500"
    assert items[0]["price"] == "1 234,50 ₽"
    assert items[0]["url"].endswith("/catalog/1")
    assert items[0]["manufacturer"] == "Бренд"


def test_missing_fields_are_skipped_and_logged():
    parser = DemoBs4Parser()
    offers = []
    for raw in parser.parse(HTML, "https://x"):
        offers.extend(parser._clean(raw))
    assert len(offers) == 1
    assert len(parser.errors) == 2


def test_demo_bs4_fixture_run():
    parser = DemoBs4Parser()
    offers = parser.run()
    assert len(offers) == 17
    assert all(isinstance(o, ParsedOffer) for o in offers)
    assert parser.errors  # the "цена по запросу" item


def test_http_error_raises_scraper_error():
    class P(BaseParser):
        key = "t"

    with mock.patch.object(requests.Session, "get", side_effect=requests.ConnectionError("boom")):
        with pytest.raises(ScraperError):
            P().fetch("https://example.invalid")


def test_http_status_error_raises_scraper_error():
    resp = mock.Mock()
    resp.raise_for_status.side_effect = requests.HTTPError("503")
    with mock.patch.object(requests.Session, "get", return_value=resp):
        with pytest.raises(ScraperError):
            DemoBs4Parser().fetch("https://example.invalid")


def test_unknown_parser():
    with pytest.raises(ScraperError):
        get_parser("nope")


def test_registry_contains_required_tools():
    assert {"demo_bs4", "demo_scrapy", "demo_selenium", "maxidom", "stroylandia", "mirkrasok"} <= set(REGISTRY)


def test_unified_format_to_dict():
    offer = ParsedOffer.from_raw(
        {"name": " Цемент ", "price": "450", "url": "https://e.ru/1", "collected_at": "2026-12-09T12:00:00"},
        store="S",
    )
    data = offer.to_dict()
    assert data["store"] == "S" and data["name"] == "Цемент" and data["price"] == "450.00"
    assert data["collected_at"].startswith("2026-12-09T12:00:00")


@pytest.mark.slow
def test_scrapy_spider_on_fixture():
    offers = get_parser("demo_scrapy").run()
    assert len(offers) == 16
    assert any(o.name == "Цемент М500 Д0" and o.unit == "мешок 25 кг" for o in offers)


def test_maxidom_parser_on_saved_fragment():
    from pathlib import Path

    from scraper.parsers.maxidom import MaxidomParser

    html = (Path(__file__).parent / "fixtures" / "maxidom_listing.html").read_text(encoding="utf-8")
    items = MaxidomParser().parse(html, "https://www.maxidom.ru/catalog/x/")
    assert len(items) == 2
    first, second = items
    assert first["price"] == "490" and first["unit"] == "25 кг" and first["manufacturer"] == "KESTO"
    assert first["url"] == "https://www.maxidom.ru/catalog/smesi-montazhnye/1001540314/"
    assert first["in_stock"] and not second["in_stock"]
    assert second["unit"] == "1 шт"


def test_maxidom_start_urls_from_env(monkeypatch):
    from scraper.parsers.maxidom import MaxidomParser

    monkeypatch.setenv("MAXIDOM_CATEGORIES", "kirpich, gipsokarton")
    assert MaxidomParser().get_start_urls() == [
        "https://www.maxidom.ru/catalog/kirpich/",
        "https://www.maxidom.ru/catalog/gipsokarton/",
    ]


def test_stroylandia_spider_parses_saved_fragment():
    from pathlib import Path

    from scrapy.http import HtmlResponse

    from scraper.scrapy_project.spiders.stroylandia_spider import StroylandiaSpider

    body = (Path(__file__).parent / "fixtures" / "stroylandia_listing.html").read_bytes()
    response = HtmlResponse(url="https://stroylandiya.ru/catalog/sukhie-smesi/", body=body, encoding="utf-8")
    items = list(StroylandiaSpider().parse(response))
    assert len(items) == 2  # карточка без data-price пропущена
    glue = items[0]
    assert glue["name"] == "Клей для плитки ЦЕРЕЗИТ CM11 25 кг"
    assert glue["price"] == "684" and glue["unit"] == "25 кг" and glue["manufacturer"] == "TSEREZIT"
    assert glue["url"] == "https://stroylandiya.ru/products/klei-dlia-plitki-ceresit-cm-11-plus-25kg/"
    assert glue["specifications"]["Раздел магазина"].endswith("Плиточный клей")
    assert items[1]["price"] == "418.5"


def test_stroylandia_start_urls(monkeypatch):
    from scraper.parsers.scrapy_parser import StroylandiaParser

    assert StroylandiaParser().get_start_urls()[0] == "https://stroylandiya.ru/catalog/sukhie-smesi/"
    monkeypatch.setenv("STROYLANDIA_CATEGORIES", "kraski")
    assert StroylandiaParser().get_start_urls() == ["https://stroylandiya.ru/catalog/kraski/"]


def test_spider_obeys_robots_txt():
    from scraper.scrapy_project.spiders.stroylandia_spider import StroylandiaSpider

    assert StroylandiaSpider.custom_settings["ROBOTSTXT_OBEY"] is True


def test_session_retries_temporary_errors():
    adapter = DemoBs4Parser().session.get_adapter("https://example.ru")
    assert adapter.max_retries.total == 3
    assert 503 in adapter.max_retries.status_forcelist


def test_mirkrasok_parser_on_saved_fragment():
    from pathlib import Path

    from scraper.parsers.mirkrasok import MirkrasokParser

    html = (Path(__file__).parent / "fixtures" / "mirkrasok_listing.html").read_text(encoding="utf-8")
    first, second = MirkrasokParser().parse(html, "https://www.mirkrasok.ru/catalog/gruntovki/")
    assert first["name"].startswith("DOMINANTA SmartWood Primer") and first["price"] == "1290"
    assert first["unit"] == "0,9 л" and first["in_stock"]
    assert first["url"] == "https://www.mirkrasok.ru/product/dominanta_smartwood_primer/sku_360000/"
    assert second["unit"] == "2,5 л" and not second["in_stock"]


def test_mirkrasok_start_urls(monkeypatch):
    from scraper.parsers.mirkrasok import MirkrasokParser

    assert MirkrasokParser().get_start_urls()[0].startswith("https://www.mirkrasok.ru/catalog/")
    monkeypatch.setenv("MIRKRASOK_CATEGORIES", "gruntovki")
    assert MirkrasokParser().get_start_urls() == ["https://www.mirkrasok.ru/catalog/gruntovki/"]
