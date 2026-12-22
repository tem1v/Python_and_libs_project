"""Price drop alerts for favorites (ТЗ, «Дополнительно»: уведомления о снижении цены).

After every scheduled scraping run users get ONE email listing favorites whose
minimal price fell by at least PRICE_DROP_THRESHOLD percent since the last alert.
"""
import logging
from collections import defaultdict
from decimal import Decimal

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Min

from analytics.services import percent_change

from .models import Favorite

logger = logging.getLogger(__name__)


def find_price_drops(threshold: float | None = None) -> dict:
    """{user: [(favorite, old_price, new_price, change_pct), ...]} and updates baselines."""
    threshold = settings.PRICE_DROP_THRESHOLD if threshold is None else threshold
    drops = defaultdict(list)
    favorites = (
        Favorite.objects.select_related("user", "product")
        .annotate(min_price=Min("product__offers__current_price"))
        .filter(min_price__isnull=False)
    )
    for fav in favorites:
        old, new = fav.last_notified_price, fav.min_price
        if old is None:
            fav.last_notified_price = new
            fav.save(update_fields=["last_notified_price"])
            continue
        change = percent_change(old, new)
        if change is not None and change <= -threshold:
            drops[fav.user].append((fav, old, new, change))
        if new != old:
            # baseline follows the price: next alert only on a further drop
            fav.last_notified_price = new
            fav.save(update_fields=["last_notified_price"])
    return drops


def build_message(items) -> str:
    lines = ["Снизились цены на товары из вашего избранного:", ""]
    for fav, old, new, change in items:
        lines.append(f"• {fav.product.name}: {old} ₽ → {new} ₽ ({change}%)")
        lines.append(f"  {settings.SITE_URL}{fav.product.get_absolute_url()}")
    lines += ["", "BuildPrice Monitor"]
    return "\n".join(lines)


def notify_price_drops(threshold: float | None = None) -> int:
    """Send alerts; returns number of emails sent."""
    sent = 0
    for user, items in find_price_drops(threshold).items():
        if not user.email:
            continue
        try:
            send_mail(
                subject=f"Цены снизились: {len(items)} товар(ов) из избранного",
                message=build_message(items),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
            )
            sent += 1
        except Exception:  # one bad address must not stop the others
            logger.exception("failed to send price alert to %s", user.email)
    return sent
