from .base import BaseParser, ScraperError
from .demo_bs4 import DemoBs4Parser
from .maxidom import MaxidomParser
from .scrapy_parser import DemoScrapyParser, StroylandiaParser
from .selenium_parser import DemoSeleniumParser

REGISTRY: dict[str, type[BaseParser]] = {
    cls.key: cls for cls in (DemoBs4Parser, DemoScrapyParser, DemoSeleniumParser, MaxidomParser, StroylandiaParser)
}


def get_parser(key: str) -> BaseParser:
    try:
        return REGISTRY[key]()
    except KeyError:
        raise ScraperError(f"unknown parser: {key}") from None


__all__ = ["REGISTRY", "BaseParser", "ScraperError", "get_parser"]
