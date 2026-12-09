"""Unified parser output contract (see ТЗ, п. 4.4).

Every parser returns a list of ``ParsedOffer``. Parsers only fetch and clean
data; validation, matching and DB writes are done in ``scraper.services``.
"""
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.utils import timezone


class ValidationError(ValueError):
    pass


_PRICE_JUNK = re.compile(r"[^\d,.\-]")


def clean_text(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace(" ", " ")).strip()


def clean_price(value) -> Decimal:
    """'1 234,50 ₽' -> Decimal('1234.50'). Raises ValidationError if invalid."""
    if value is None:
        raise ValidationError("price is missing")
    if isinstance(value, (int, float, Decimal)):
        raw = str(value)
    else:
        raw = _PRICE_JUNK.sub("", str(value).replace(" ", "").replace(" ", ""))
        # "1.234,50" -> "1234.50"; "1234,5" -> "1234.5"
        if "," in raw and "." in raw:
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", ".")
    try:
        price = Decimal(raw).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValidationError(f"invalid price: {value!r}") from None
    if price <= 0:
        raise ValidationError(f"price must be positive: {value!r}")
    return price


@dataclass
class ParsedOffer:
    store: str
    name: str
    price: Decimal
    url: str
    manufacturer: str = ""
    unit: str = ""
    specifications: dict = field(default_factory=dict)
    in_stock: bool = True
    collected_at: datetime = field(default_factory=timezone.now)

    @classmethod
    def from_raw(cls, raw: dict, store: str) -> "ParsedOffer":
        name = clean_text(raw.get("name"))
        url = clean_text(raw.get("url"))
        if not name:
            raise ValidationError("name is missing")
        if not url:
            raise ValidationError("url is missing")
        collected = raw.get("collected_at") or timezone.now()
        if isinstance(collected, str):
            collected = datetime.fromisoformat(collected)
        if timezone.is_naive(collected):
            collected = timezone.make_aware(collected)
        return cls(
            store=clean_text(raw.get("store")) or store,
            name=name,
            price=clean_price(raw.get("price")),
            url=url,
            manufacturer=clean_text(raw.get("manufacturer")),
            unit=clean_text(raw.get("unit")),
            specifications=raw.get("specifications") or {},
            in_stock=bool(raw.get("in_stock", True)),
            collected_at=collected,
        )

    def to_dict(self) -> dict:
        data = asdict(self)
        data["price"] = str(self.price)
        data["collected_at"] = self.collected_at.isoformat()
        return data
