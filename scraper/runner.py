"""Runs parsers and records results in ScrapingLog.

A failure of one source never stops the others (ТЗ, п. 8).
"""
import logging
import threading
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

from .models import ScrapingLog
from .parsers import REGISTRY, get_parser
from .services import get_store, save_offer

logger = logging.getLogger(__name__)
_lock = threading.Lock()

# a "running" log older than this is treated as stale (process was killed)
STALE_AFTER = timedelta(hours=2)


def run_parser(
    key: str,
    trigger: str = ScrapingLog.Trigger.COMMAND,
    parser=None,
    source_url: str = "",
) -> ScrapingLog:
    log = ScrapingLog.objects.create(parser_key=key, trigger=trigger, source_url=source_url)
    errors: list[str] = []
    try:
        parser = parser or get_parser(key)
        # a pasted link must not overwrite the store's own parser key
        store = get_store(parser.store_name, parser.website, parser.key if parser.key in REGISTRY else "")
        log.store = store
        log.save(update_fields=["store"])

        offers = parser.run()
        errors.extend(parser.errors)
        log.items_found = len(offers) + len(parser.errors)
        for offer in offers:
            try:
                result = save_offer(offer, store)
                log.items_saved += 1
                if source_url and len(offers) == 1:
                    log.result_product = result.store_product.product
            except Exception as exc:  # keep going with the rest
                logger.exception("[%s] failed to save %s", key, offer.url)
                errors.append(f"{offer.url}: {exc}")
        log.status = ScrapingLog.Status.PARTIAL if errors else ScrapingLog.Status.SUCCESS
    except Exception as exc:
        logger.exception("[%s] parser failed", key)
        errors.append(str(exc))
        log.status = ScrapingLog.Status.FAILED
    log.errors_count = len(errors)
    log.message = "\n".join(errors)[:10000]
    log.finished_at = timezone.now()
    log.save()
    return log


def run_all(
    keys: list[str] | None = None, trigger: str = ScrapingLog.Trigger.COMMAND
) -> list[ScrapingLog]:
    keys = keys or [k for k in settings.SCRAPER_ENABLED_PARSERS if k in REGISTRY]
    return [run_parser(key, trigger) for key in keys]


def run_link(target, trigger: str = ScrapingLog.Trigger.MANUAL) -> ScrapingLog:
    """Scrape one pasted link (see scraper.link.classify)."""
    from .parsers.product_page import ProductPageParser

    if target.kind == "category":
        parser = get_parser(target.parser_key, start_urls=[target.url])
        return run_parser(target.parser_key, trigger, parser=parser, source_url=target.url)
    parser = ProductPageParser(target.url, store_name=target.store_name, website=target.website)
    return run_parser("link", trigger, parser=parser, source_url=target.url)


def has_active_run() -> bool:
    """True if any process (web, scheduler, CLI) is scraping right now.

    Checked through the DB, so it works across containers.
    """
    return ScrapingLog.objects.filter(
        status=ScrapingLog.Status.RUNNING, started_at__gte=timezone.now() - STALE_AFTER
    ).exists()


def is_running() -> bool:
    return _lock.locked() or has_active_run()


def start_in_background(keys: list[str] | None = None) -> bool:
    """Start scraping in a daemon thread so HTTP requests are not blocked.

    Returns False if a run is already in progress (here or in another process).
    """
    return _start(lambda: run_all(keys, trigger=ScrapingLog.Trigger.MANUAL))


def start_link_in_background(link_target) -> bool:
    return _start(lambda: run_link(link_target, trigger=ScrapingLog.Trigger.MANUAL))


def _start(job) -> bool:
    if not _lock.acquire(blocking=False):
        return False
    if has_active_run():
        _lock.release()
        return False

    def target():
        try:
            close_old_connections()
            job()
        finally:
            close_old_connections()
            _lock.release()

    threading.Thread(target=target, name="scraper-run", daemon=True).start()
    return True
