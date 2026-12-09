"""BeautifulSoup parser for the demo store "СтройБаза (демо)".

Real stores are added the same way: subclass BaseParser, set start_urls
and implement parse() with the store's CSS selectors.
"""
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import BaseParser, fixture_url


class DemoBs4Parser(BaseParser):
    key = "demo_bs4"
    store_name = "СтройБаза (демо)"
    website = "https://stroybaza-demo.example"

    def get_start_urls(self):
        return [fixture_url("demo_store_a.html")]

    def parse(self, html, url):
        soup = BeautifulSoup(html, "lxml")
        items = []
        for card in soup.select("div.product-card"):
            link = card.select_one("a.product-card__title")
            price = card.select_one(".product-card__price")
            specs = {
                li.select_one(".spec-name").get_text(strip=True): li.select_one(
                    ".spec-value"
                ).get_text(strip=True)
                for li in card.select("ul.specs li")
                if li.select_one(".spec-name") and li.select_one(".spec-value")
            }
            items.append(
                {
                    "name": link.get_text(strip=True) if link else None,
                    "url": urljoin(self.website + "/", link["href"]) if link else None,
                    "price": price.get_text(strip=True) if price else None,
                    "manufacturer": card.get("data-brand", ""),
                    "unit": (card.select_one(".product-card__unit") or {}).get_text(strip=True)
                    if card.select_one(".product-card__unit")
                    else "",
                    "in_stock": "out-of-stock" not in card.get("class", []),
                    "specifications": specs,
                }
            )
        return items
