"""Runs a Scrapy spider in a subprocess and converts its output.

A subprocess is used because the Twisted reactor cannot be restarted inside
a long-living Django process (web worker / background thread).
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings

from .base import BaseParser, ScraperError, fixture_url


class ScrapyParser(BaseParser):
    spider_file: str = ""

    def run(self):
        base = Path(settings.BASE_DIR)
        spider_path = base / "scraper" / "scrapy_project" / "spiders" / self.spider_file
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "items.json"
            cmd = [
                sys.executable, "-m", "scrapy", "runspider", str(spider_path),
                "-O", str(out),
                "-a", f"start_urls={','.join(self.get_start_urls())}",
                "-a", f"store_name={self.store_name}",
                "-a", f"website={self.website}",
                "-s", "LOG_LEVEL=WARNING",
                "-s", f"USER_AGENT={settings.SCRAPER_USER_AGENT}",
                "-s", f"DOWNLOAD_DELAY={settings.SCRAPER_REQUEST_DELAY}",
            ]
            env = {**os.environ, "SCRAPY_SETTINGS_MODULE": "scraper.scrapy_project.settings"}
            try:
                proc = subprocess.run(
                    cmd, cwd=base, env=env, capture_output=True, text=True, timeout=600
                )
            except subprocess.TimeoutExpired as exc:
                raise ScraperError("scrapy spider timed out") from exc
            if proc.returncode != 0 or not out.exists():
                raise ScraperError(f"scrapy failed: {proc.stderr[-2000:]}")
            raw_items = json.loads(out.read_text(encoding="utf-8") or "[]")
        offers = []
        for raw in raw_items:
            offers.extend(self._clean(raw))
        return offers


class DemoScrapyParser(ScrapyParser):
    key = "demo_scrapy"
    store_name = "СтройМаркет (демо)"
    website = "https://stroymarket-demo.example"
    spider_file = "demo_spider.py"

    def get_start_urls(self):
        return [fixture_url("demo_store_b.html")]


STROYLANDIA_CATEGORIES = [
    "sukhie-smesi",
    "shpatlevka",
    "gruntovki",
    "teploizoliatsiia",
    "penopolistirolnye-plity",
    "krovelnye-materialy",
    "profil-stroitelnyi",
    "kraski",
]


class StroylandiaParser(ScrapyParser):
    """Реальный магазин «Стройландия» через Scrapy. Категории — STROYLANDIA_CATEGORIES."""

    key = "stroylandia"
    store_name = "Стройландия"
    website = "https://stroylandiya.ru"
    spider_file = "stroylandia_spider.py"

    def get_start_urls(self):
        slugs = os.environ.get("STROYLANDIA_CATEGORIES")
        slugs = [s.strip() for s in slugs.split(",")] if slugs else STROYLANDIA_CATEGORIES
        return [f"{self.website}/catalog/{slug}/" for slug in slugs if slug]
