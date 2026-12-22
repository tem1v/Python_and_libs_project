"""Scrapy-паук реального магазина «Стройландия» (stroylandiya.ru).

Карточки в листинге категории отдаются сервером, данные товара лежат
в data-атрибутах (data-name, data-price, data-brand, data-category).
robots.txt запрещает пагинацию (?PAGEN) и параметры, поэтому обходим
только первые страницы категорий /catalog/<slug>/ и соблюдаем robots.txt.

Запуск отдельно:
    scrapy runspider scraper/scrapy_project/spiders/stroylandia_spider.py \
        -a start_urls=https://stroylandiya.ru/catalog/sukhie-smesi/ -O items.json
"""
import re
from datetime import datetime

import scrapy

UNIT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(кг|г|л|мл|м2|м²|м3|м³|шт)(?![а-я])", re.IGNORECASE)


class StroylandiaSpider(scrapy.Spider):
    name = "stroylandia"
    allowed_domains = ["stroylandiya.ru"]
    custom_settings = {"ROBOTSTXT_OBEY": True}

    def __init__(self, start_urls="", store_name="Стройландия", website="https://stroylandiya.ru", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.start_urls = [u for u in start_urls.split(",") if u]
        self.store_name = store_name
        self.website = website.rstrip("/")

    def parse(self, response):
        for card in response.css('[data-service-locator="product"][data-price]'):
            name = card.attrib.get("data-name", "").strip()
            href = card.css('a[href^="/products/"]::attr(href)').get()
            unit = UNIT_RE.search(name)
            yield {
                "store": self.store_name,
                "name": name,
                "url": response.urljoin(href) if href else None,
                "price": card.attrib.get("data-price"),
                "manufacturer": card.attrib.get("data-brand", "").strip().upper(),
                "unit": f"{unit.group(1)} {unit.group(2).lower()}" if unit else "1 шт",
                "specifications": {
                    "Артикул": card.attrib.get("data-id", ""),
                    "Раздел магазина": card.attrib.get("data-category", ""),
                },
                "collected_at": datetime.now().isoformat(timespec="seconds"),
            }
