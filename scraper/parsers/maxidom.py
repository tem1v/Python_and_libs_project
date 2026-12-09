"""Парсер реального магазина «Максидом» (maxidom.ru), BeautifulSoup.

Карточки товаров в листинге категорий отрисовываются на сервере и размечены
schema.org-микроразметкой (itemprop="name"/"url"/"price"), поэтому Selenium не нужен.
robots.txt запрещает /search/ и сортировку (?sort), поэтому обходим только
страницы категорий /catalog/<slug>/ и соблюдаем задержку SCRAPER_REQUEST_DELAY.
"""
import os
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import BaseParser

DEFAULT_CATEGORIES = [
    "shpatlevki-suhie-tsementnye",
    "smesi-montazhnye",
    "gipsokarton",
    "kirpich",
]

_UNIT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(кг|г|л|мл|м2|м²|м3|м³|шт)\b", re.IGNORECASE)


class MaxidomParser(BaseParser):
    key = "maxidom"
    store_name = "Максидом"
    website = "https://www.maxidom.ru"

    def get_start_urls(self):
        slugs = os.environ.get("MAXIDOM_CATEGORIES")
        slugs = [s.strip() for s in slugs.split(",")] if slugs else DEFAULT_CATEGORIES
        return [f"{self.website}/catalog/{slug}/" for slug in slugs if slug]

    def parse(self, html, url):
        soup = BeautifulSoup(html, "lxml")
        items = []
        for card in soup.select('[itemtype$="schema.org/Product"], .l-product'):
            name_el = card.select_one('[itemprop="name"]')
            link_el = card.select_one('a[itemprop="url"]') or card.select_one(".l-product__name a")
            price_el = card.select_one('[itemprop="price"]')
            if not (name_el or link_el):
                continue
            name = name_el.get_text(" ", strip=True) if name_el else link_el.get_text(" ", strip=True)
            price = None
            if price_el is not None:
                price = price_el.get("content") or price_el.get_text(strip=True)
            specs = {}
            for li in card.select(".lvl1__product-body-line-info-props li"):
                value = li.find("span")
                key = li.get_text(" ", strip=True).split(":", 1)[0]
                if value and key:
                    specs[key] = value.get_text(strip=True)
            unit_match = _UNIT_RE.search(name)
            available = card.select_one(".lvl1__product-body-line-info-available")
            items.append(
                {
                    "name": name,
                    "url": urljoin(self.website, link_el["href"]) if link_el else None,
                    "price": price,
                    "manufacturer": specs.get("Бренд") or specs.get("Производитель", ""),
                    "unit": f"{unit_match.group(1)} {unit_match.group(2)}" if unit_match else "1 шт",
                    "in_stock": bool(available and "В наличии" in available.get_text()),
                    "specifications": specs,
                }
            )
        # одна карточка может совпасть с обоими селекторами — убираем дубли по url
        unique = {}
        for item in items:
            unique.setdefault(item["url"], item)
        return list(unique.values())
