"""Catalog business operations."""
from django.db import transaction

from favorites.models import Favorite

from .models import Product


@transaction.atomic
def merge_products(target: Product, sources) -> int:
    """Move offers (with history) and favorites of ``sources`` into ``target``,
    delete the sources and mark ``target`` as verified. Returns merged count.

    Future scrapes find offers by (store, url), so merged offers stay on target.
    """
    merged = 0
    for source in sources:
        if source.pk == target.pk:
            continue
        source.offers.update(product=target)
        for fav in Favorite.objects.filter(product=source):
            if Favorite.objects.filter(user_id=fav.user_id, product=target).exists():
                fav.delete()
            else:
                fav.product = target
                fav.save(update_fields=["product"])
        source.delete()
        merged += 1
    if merged and not target.is_verified:
        target.is_verified = True
        target.save(update_fields=["is_verified"])
    return merged
