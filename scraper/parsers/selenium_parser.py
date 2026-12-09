"""Selenium parser for dynamic (JS-rendered) pages.

Requires Chrome/Chromium + chromedriver. If the browser is unavailable the
parser raises ScraperError and only this source fails (other sources keep
running).
"""
from bs4 import BeautifulSoup

from .base import BaseParser, ScraperError, fixture_url


class SeleniumParser(BaseParser):
    wait_selector: str = "body"

    def fetch(self, url):
        try:
            from selenium import webdriver
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support import expected_conditions as EC
            from selenium.webdriver.support.ui import WebDriverWait
        except ImportError as exc:  # pragma: no cover
            raise ScraperError("selenium is not installed") from exc
        options = webdriver.ChromeOptions()
        for arg in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage"):
            options.add_argument(arg)
        try:
            driver = webdriver.Chrome(options=options)
        except Exception as exc:
            raise ScraperError(f"cannot start Chrome: {exc}") from exc
        try:
            driver.get(url)
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, self.wait_selector))
            )
            return driver.page_source
        finally:
            driver.quit()


class DemoSeleniumParser(SeleniumParser):
    key = "demo_selenium"
    store_name = "Лесоторг (демо)"
    website = "https://lesotorg-demo.example"
    wait_selector = ".item[data-ready='1']"

    def get_start_urls(self):
        return [fixture_url("demo_store_c.html")]

    def parse(self, html, url):
        soup = BeautifulSoup(html, "lxml")
        return [
            {
                "name": el.get("data-name"),
                "price": el.get("data-price"),
                "unit": el.get("data-unit", ""),
                "manufacturer": el.get("data-brand", ""),
                "url": self.website + el.get("data-href", ""),
            }
            for el in soup.select(".item")
        ]
