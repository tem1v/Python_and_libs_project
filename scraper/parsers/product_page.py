"""Universal parser for a single product page of (almost) any online store.

Most stores describe the product with schema.org markup for search engines:
JSON-LD (<script type="application/ld+json">), microdata (itemprop="price")
or OpenGraph tags. We read those, so no site-specific selectors are needed.
"""
import json
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from catalog.units import unit_from_name

from .base import BaseParser


def _as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _is_product(node) -> bool:
    types = _as_list(node.get("@type")) if isinstance(node, dict) else []
    return any(str(t).lower().endswith("product") for t in types)


def _iter_jsonld(soup):
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or script.get_text() or "")
        except (ValueError, TypeError):
            continue
        stack = _as_list(data)
        while stack:
            node = stack.pop(0)
            if isinstance(node, dict):
                yield node
                stack.extend(_as_list(node.get("@graph")))


def _from_jsonld(soup) -> dict | None:
    for node in _iter_jsonld(soup):
        if not _is_product(node):
            continue
        price, available = None, True
        for offer in _as_list(node.get("offers")):
            if not isinstance(offer, dict):
                continue
            price = offer.get("price") or offer.get("lowPrice")
            available = "outofstock" not in str(offer.get("availability", "")).lower()
            if price:
                break
        brand = node.get("brand")
        if isinstance(brand, dict):
            brand = brand.get("name")
        return {"name": node.get("name"), "price": price, "manufacturer": brand or "", "in_stock": available}
    return None


def _from_microdata(soup) -> dict | None:
    scope = soup.select_one('[itemtype*="schema.org/Product"]')
    price_el = soup.select_one('[itemprop="price"]')
    if not scope and not price_el:
        return None
    name_el = (scope.select_one('[itemprop="name"]') if scope else None) or soup.select_one('[itemprop="name"]')
    brand_el = soup.select_one('[itemprop="brand"]')
    availability = soup.select_one('[itemprop="availability"]')
    avail_text = (availability.get("href") or availability.get("content") or "") if availability else ""
    return {
        "name": name_el.get_text(" ", strip=True) if name_el else None,
        "price": (price_el.get("content") or price_el.get_text(strip=True)) if price_el else None,
        "manufacturer": brand_el.get("content") or brand_el.get_text(" ", strip=True) if brand_el else "",
        "in_stock": "outofstock" not in avail_text.lower(),
    }


def _from_opengraph(soup) -> dict | None:
    price = soup.select_one('meta[property="product:price:amount"], meta[property="og:price:amount"]')
    title = soup.select_one('meta[property="og:title"]')
    if not price:
        return None
    return {"name": title.get("content") if title else None, "price": price.get("content")}


def extract_product(html: str) -> dict | None:
    """Product name/price/brand from structured data, first match wins."""
    soup = BeautifulSoup(html, "lxml")
    h1 = soup.find("h1")
    for extractor in (_from_jsonld, _from_microdata, _from_opengraph):
        data = extractor(soup)
        if not data or not data.get("price"):
            continue
        if not data.get("name") and h1:
            data["name"] = h1.get_text(" ", strip=True)
        if data.get("name"):
            return data
    return None


class ProductPageParser(BaseParser):
    """One product page by URL. Store name/website come from the URL or a known store."""

    key = "link"

    def __init__(self, url: str, store_name: str = "", website: str = ""):
        super().__init__(start_urls=[url])
        host = urlparse(url).netloc.removeprefix("www.")
        self.store_name = store_name or host
        self.website = website or f"{urlparse(url).scheme}://{urlparse(url).netloc}"

    def parse(self, html, url):
        data = extract_product(html)
        if data is None:
            self.errors.append(
                f"{url}: на странице нет данных о товаре (schema.org Product / цена). "
                "Возможно, это не страница товара или сайт рисует её JavaScript'ом."
            )
            return []
        name = " ".join(str(data["name"]).split())
        return [
            {
                "name": name,
                "price": data["price"],
                "url": url,
                "manufacturer": str(data.get("manufacturer") or "").strip(),
                "unit": unit_from_name(name),
                "in_stock": data.get("in_stock", True),
            }
        ]
