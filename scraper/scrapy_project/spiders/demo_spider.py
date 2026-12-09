"""Scrapy spider for the demo store "МаксиДом-Строй (демо)".

Run standalone:
    scrapy runspider scraper/scrapy_project/spiders/demo_spider.py \
        -a start_urls=file:///abs/path/demo_store_b.html -O items.json
"""
from datetime import datetime

import scrapy


class DemoStoreSpider(scrapy.Spider):
    name = "demo_store"
    custom_settings = {"ROBOTSTXT_OBEY": False}  # local fixture; real stores obey robots.txt

    def __init__(self, start_urls="", store_name="", website="", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.start_urls = [u for u in start_urls.split(",") if u]
        self.store_name = store_name
        self.website = website

    def parse(self, response):
        for row in response.css("table.catalog tr.item"):
            yield {
                "store": self.store_name,
                "name": row.css("td.name a::text").get(),
                "url": self.website + (row.css("td.name a::attr(href)").get() or ""),
                "manufacturer": row.css("td.brand::text").get(default=""),
                "price": row.css("td.price::text").get(),
                "unit": row.css("td.unit::text").get(default=""),
                "in_stock": row.attrib.get("data-stock", "1") == "1",
                "collected_at": datetime.now().isoformat(timespec="seconds"),
            }
        next_page = response.css("a.next::attr(href)").get()
        if next_page:
            yield response.follow(next_page, self.parse)
