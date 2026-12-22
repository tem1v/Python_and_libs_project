"""Service layer: validates parsed offers, matches them to products and
persists offers + price history. Parsers never write to the DB directly.
"""
import logging
from dataclasses import dataclass

from django.db import transaction
from django.utils.text import slugify

from catalog.matching import DEFAULT_CATEGORIES, guess_category_slug
from catalog.models import Category, PriceHistory, Product, Store, StoreProduct

from .schemas import ParsedOffer

logger = logging.getLogger(__name__)


@dataclass
class SaveResult:
    store_product: StoreProduct
    product_created: bool = False
    offer_created: bool = False
    price_changed: bool = False


def get_category(slug: str) -> Category:
    name = DEFAULT_CATEGORIES.get(slug, DEFAULT_CATEGORIES["other"])
    category, _ = Category.objects.get_or_create(
        slug=slug if slug in DEFAULT_CATEGORIES else "other",
        defaults={"name": name},
    )
    return category


def match_product(offer: ParsedOffer) -> tuple[Product, bool]:
    """Find a product by normalized name + manufacturer + packaging, or create
    a new unverified one (it then shows up in admin for manual review)."""
    key = Product.build_match_key(offer.name, offer.manufacturer, offer.unit)
    product = Product.objects.filter(match_key=key).first()
    if product:
        return product, False
    product = Product.objects.create(
        name=offer.name,
        manufacturer=offer.manufacturer,
        unit=offer.unit,
        category=get_category(
            guess_category_slug(offer.name, hint=(offer.specifications or {}).get("Раздел магазина", ""))
        ),
        specifications=offer.specifications,
        match_key=key,
        is_verified=False,
    )
    return product, True


def get_store(name: str, website: str = "", parser_key: str = "") -> Store:
    store, created = Store.objects.get_or_create(
        name=name,
        defaults={"website": website or f"https://{slugify(name, allow_unicode=False) or 'store'}.example", "parser_key": parser_key},
    )
    if not created and parser_key and store.parser_key != parser_key:
        store.parser_key = parser_key
        store.save(update_fields=["parser_key"])
    return store


@transaction.atomic
def save_offer(offer: ParsedOffer, store: Store) -> SaveResult:
    """Create/update a StoreProduct and append PriceHistory when price changes."""
    existing = (
        StoreProduct.objects.select_for_update()
        .filter(store=store, url=offer.url)
        .first()
    )
    if existing is None:
        product, product_created = match_product(offer)
        sp = StoreProduct.objects.create(
            product=product,
            store=store,
            url=offer.url,
            current_price=offer.price,
            in_stock=offer.in_stock,
            last_updated=offer.collected_at,
        )
        PriceHistory.objects.create(store_product=sp, price=offer.price, recorded_at=offer.collected_at)
        return SaveResult(sp, product_created=product_created, offer_created=True, price_changed=True)

    changed = existing.current_price != offer.price
    if changed:
        existing.current_price = offer.price
        PriceHistory.objects.create(
            store_product=existing, price=offer.price, recorded_at=offer.collected_at
        )
    existing.in_stock = offer.in_stock
    existing.last_updated = offer.collected_at
    existing.save(update_fields=["current_price", "in_stock", "last_updated"])
    return SaveResult(existing, price_changed=changed)
