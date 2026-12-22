import logging
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from scraper.schemas import ParsedOffer, ValidationError

logger = logging.getLogger(__name__)


class ScraperError(Exception):
    """Source-level error (HTTP error, driver missing, ...)."""


class BaseParser:
    """Base class for all store parsers.

    Subclasses set ``key``, ``store_name``, ``website``, ``start_urls`` and
    implement ``parse(html, url) -> list[dict]`` returning raw dicts in the
    unified format. ``run()`` cleans them into ``ParsedOffer`` objects.
    """

    key: str = ""
    store_name: str = ""
    website: str = ""
    start_urls: list[str] = []

    def __init__(self, start_urls: list[str] | None = None):
        self.errors: list[str] = []
        # explicit URLs (e.g. a category link pasted by an admin) override defaults
        self.start_urls_override = list(start_urls) if start_urls else None
        self.session = requests.Session()
        self.session.headers["User-Agent"] = settings.SCRAPER_USER_AGENT
        # retry temporary failures: timeouts, DNS hiccups, 429 and 5xx (1s, 2s, 4s)
        retry = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",),
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(max_retries=retry)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    # --- fetching -------------------------------------------------------
    def fetch(self, url: str) -> str:
        if url.startswith("file://"):
            path = Path(urlparse(url).path)
            try:
                return path.read_text(encoding="utf-8")
            except OSError as exc:
                raise ScraperError(f"cannot read {path}: {exc}") from exc
        try:
            response = self.session.get(url, timeout=settings.SCRAPER_TIMEOUT)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise ScraperError(f"HTTP error for {url}: {exc}") from exc
        response.encoding = response.encoding or "utf-8"
        return response.text

    # --- parsing --------------------------------------------------------
    def parse(self, html: str, url: str) -> list[dict]:
        raise NotImplementedError

    def get_start_urls(self) -> list[str]:
        return list(self.start_urls)

    def urls(self) -> list[str]:
        return self.start_urls_override or self.get_start_urls()

    def run(self) -> list[ParsedOffer]:
        offers: list[ParsedOffer] = []
        for i, url in enumerate(self.urls()):
            if i and not url.startswith("file://"):
                time.sleep(settings.SCRAPER_REQUEST_DELAY)  # be polite
            html = self.fetch(url)
            for raw in self.parse(html, url):
                offers.extend(self._clean(raw))
        return offers

    def _clean(self, raw: dict) -> list[ParsedOffer]:
        try:
            return [ParsedOffer.from_raw(raw, store=self.store_name)]
        except ValidationError as exc:
            self.errors.append(f"{raw.get('url') or raw.get('name')}: {exc}")
            logger.warning("[%s] skipped item: %s", self.key, exc)
            return []


def fixture_url(filename: str) -> str:
    return (Path(settings.BASE_DIR) / "scraper" / "fixtures" / filename).as_uri()
