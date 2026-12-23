from .base import BaseParser, ScraperError
from .demo_bs4 import DemoBs4Parser
from .maxidom import MaxidomParser
from .mirkrasok import MirkrasokParser
from .scrapy_parser import DemoScrapyParser, StroylandiaParser
from .selenium_parser import DemoSeleniumParser

REGISTRY: dict[str, type[BaseParser]] = {
    cls.key: cls for cls in (DemoBs4Parser, DemoScrapyParser, DemoSeleniumParser, MaxidomParser, StroylandiaParser, MirkrasokParser)
}


def get_parser(key: str, start_urls: list[str] | None = None) -> BaseParser:
    try:
        return REGISTRY[key](start_urls=start_urls)
    except KeyError:
        raise ScraperError(f"unknown parser: {key}") from None


__all__ = ["REGISTRY", "BaseParser", "ScraperError", "get_parser"]
