"""Парсер реального магазина «Мир Красок» (mirkrasok.ru), BeautifulSoup.

Листинг раздела отдаётся сервером: каждая карточка — schema.org Product с
названием (meta description), ценой и ссылкой в Offer. robots.txt запрещает
параметры (*?*) и пагинацию (PAGEN), поэтому обходим только первые страницы
разделов /catalog/<slug>/ с паузой SCRAPER_REQUEST_DELAY. Сайт доступен и с
зарубежных серверов, поэтому подходит для автосбора в облаке.
"""
import os
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from catalog.units import unit_from_name

from .base import BaseParser

DEFAULT_CATEGORIES = [
    "kraski_i_emali_dlya_vnutrennikh_rabot",
    "kraski_i_emali_dlya_naruzhnykh_rabot",
    "gruntovki",
    "gotovye_shpatlevki",
    "laki_i_masla",
    "antiseptiki_i_propitki_dlya_dereva",
]


def _value(el) -> str:
    if el is None:
        return ""
    return (el.get("content") or el.get("href") or el.get_text(" ", strip=True) or "").strip()


class MirkrasokParser(BaseParser):
    key = "mirkrasok"
    store_name = "Мир Красок"
    website = "https://www.mirkrasok.ru"

    def get_start_urls(self):
        slugs = os.environ.get("MIRKRASOK_CATEGORIES")
        slugs = [s.strip() for s in slugs.split(",")] if slugs else DEFAULT_CATEGORIES
        return [f"{self.website}/catalog/{slug.strip('/')}/" for slug in slugs if slug]

    def parse(self, html, url):
        soup = BeautifulSoup(html, "lxml")
        items = {}
        for card in soup.select('[itemprop="itemListElement"][itemtype$="schema.org/Product"]'):
            name = _value(card.select_one('[itemprop="name"]')) or _value(
                card.select_one('meta[itemprop="description"]')
            )
            link = card.select_one('[itemprop="offers"] [itemprop="url"]') or card.select_one('a[href^="/product/"]')
            href = _value(link)
            if not href:
                continue
            full_url = urljoin(self.website + "/", href)
            availability = _value(card.select_one('[itemprop="availability"]')).lower()
            items.setdefault(
                full_url,
                {
                    "name": " ".join(name.split()),
                    "url": full_url,
                    "price": _value(card.select_one('[itemprop="offers"] [itemprop="price"]')) or None,
                    "manufacturer": _value(card.select_one('[itemprop="brand"]')),
                    "unit": unit_from_name(name),
                    "in_stock": "outofstock" not in availability,
                    "specifications": {"Артикул": card.get("data-tab-id", "")},
                },
            )
        return list(items.values())
