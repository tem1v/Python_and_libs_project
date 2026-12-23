"""Scraping by a pasted link: decide what the URL is and whether we may fetch it.

* category of a known store  -> that store's parser with this URL
  (maxidom.ru/catalog/<slug>/, stroylandiya.ru/catalog/<slug>/)
* product page of any store  -> universal ProductPageParser (schema.org markup)
"""
import re
from dataclasses import dataclass
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests
from django.conf import settings


class LinkError(ValueError):
    """User-facing reason why the link cannot be scraped (in Russian)."""


@dataclass(frozen=True)
class KnownStore:
    parser_key: str
    name: str
    website: str
    category_re: re.Pattern
    product_re: re.Pattern


KNOWN_STORES = {
    "maxidom.ru": KnownStore(
        "maxidom", "Максидом", "https://www.maxidom.ru",
        category_re=re.compile(r"^/catalog/[a-z0-9_-]+/?$"),
        product_re=re.compile(r"^/catalog/[a-z0-9_-]+/\d+/?$"),
    ),
    "mirkrasok.ru": KnownStore(
        "mirkrasok", "Мир Красок", "https://www.mirkrasok.ru",
        category_re=re.compile(r"^/catalog/[a-z0-9_-]+(/[a-z0-9_-]+)*/?$"),
        product_re=re.compile(r"^/product/[a-z0-9_-]+/(sku_\d+/)?$"),
    ),
    "stroylandiya.ru": KnownStore(
        "stroylandia", "Стройландия", "https://stroylandiya.ru",
        category_re=re.compile(r"^/catalog/[a-z0-9_-]+(/[a-z0-9_-]+)*/?$"),
        product_re=re.compile(r"^/products/[a-z0-9_-]+/?$"),
    ),
}


@dataclass(frozen=True)
class LinkTarget:
    url: str
    kind: str  # "category" | "product"
    store_name: str
    website: str
    parser_key: str | None = None  # for categories of known stores

    @property
    def kind_display(self) -> str:
        return "раздел каталога" if self.kind == "category" else "страница товара"


def _host(netloc: str) -> str:
    return netloc.lower().split(":")[0].removeprefix("www.")


def classify(raw_url: str) -> LinkTarget:
    url = (raw_url or "").strip()
    if not url:
        raise LinkError("Вставьте ссылку")
    if "://" not in url:
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or "." not in parsed.netloc:
        raise LinkError("Это не похоже на ссылку на сайт магазина")
    host = _host(parsed.netloc)
    known = KNOWN_STORES.get(host)
    clean = parsed._replace(fragment="").geturl()
    if known:
        path = parsed.path or "/"
        if known.product_re.match(path):
            return LinkTarget(clean, "product", known.name, known.website)
        if known.category_re.match(path):
            if parsed.query:
                raise LinkError(
                    f"Для {known.name} уберите из ссылки параметры после «?» "
                    "(фильтры и страницы запрещены robots.txt магазина)"
                )
            return LinkTarget(clean, "category", known.name, known.website, known.parser_key)
        raise LinkError(f"Это не раздел каталога и не товар {known.name}")
    return LinkTarget(clean, "product", host, f"{parsed.scheme}://{parsed.netloc}")


def check_robots(url: str) -> None:
    """Raise LinkError if the site's robots.txt forbids this URL for our bot."""
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        response = requests.get(
            robots_url, timeout=min(settings.SCRAPER_TIMEOUT, 10),
            headers={"User-Agent": settings.SCRAPER_USER_AGENT},
        )
    except requests.RequestException as exc:
        raise LinkError(f"Сайт не отвечает: {parsed.netloc}") from exc
    if response.status_code in (401, 403):
        raise LinkError("Сайт закрыт от автоматического доступа (robots.txt недоступен: доступ запрещён)")
    if response.status_code >= 400:
        return  # no robots.txt -> everything allowed (RFC 9309)
    rules = RobotFileParser()
    rules.parse(response.text.splitlines())
    if not rules.can_fetch(settings.SCRAPER_USER_AGENT, url):
        raise LinkError("robots.txt этого сайта запрещает собирать эту страницу")


def validate(raw_url: str, check_robots_txt: bool = True) -> LinkTarget:
    target = classify(raw_url)
    if check_robots_txt:
        check_robots(target.url)
    return target
