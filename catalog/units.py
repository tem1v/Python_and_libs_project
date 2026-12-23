"""Unit / packaging normalization.

"мешок 25 кг" -> (Decimal("25"), "kg"); "лист 2500x1200 мм" -> (None, "")
Used to avoid comparing products with different packaging directly.
"""
import re
from decimal import Decimal, InvalidOperation

# alias -> (base unit, multiplier to base)
UNIT_ALIASES = {
    "кг": ("kg", Decimal("1")),
    "kg": ("kg", Decimal("1")),
    "г": ("kg", Decimal("0.001")),
    "гр": ("kg", Decimal("0.001")),
    "т": ("kg", Decimal("1000")),
    "л": ("l", Decimal("1")),
    "l": ("l", Decimal("1")),
    "мл": ("l", Decimal("0.001")),
    "м3": ("m3", Decimal("1")),
    "м³": ("m3", Decimal("1")),
    "куб.м": ("m3", Decimal("1")),
    "м2": ("m2", Decimal("1")),
    "м²": ("m2", Decimal("1")),
    "кв.м": ("m2", Decimal("1")),
    "м": ("m", Decimal("1")),
    "шт": ("pcs", Decimal("1")),
    "лист": ("pcs", Decimal("1")),
    "рулон": ("pcs", Decimal("1")),
}

_UNIT_RE = re.compile(
    r"(?P<qty>\d+(?:[.,]\d+)?)\s*(?P<unit>куб\.м|кв\.м|м3|м³|м2|м²|кг|kg|гр|г|т|мл|лист|рулон|л|l|шт|м)\b",
    re.IGNORECASE,
)


def normalize_unit(text: str | None) -> tuple[Decimal | None, str]:
    """Return (quantity in base units, base unit) or (None, "") if unknown."""
    if not text:
        return None, ""
    match = _UNIT_RE.search(text.lower().replace(" ", " "))
    if not match:
        word = text.strip().lower().split()[0] if text.strip() else ""
        if word in UNIT_ALIASES:
            base, mult = UNIT_ALIASES[word]
            return mult, base
        return None, ""
    try:
        qty = Decimal(match.group("qty").replace(",", "."))
    except InvalidOperation:
        return None, ""
    base, mult = UNIT_ALIASES[match.group("unit").lower()]
    return qty * mult, base


def price_per_base_unit(price: Decimal, unit: str) -> Decimal | None:
    qty, _ = normalize_unit(unit)
    if not qty:
        return None
    return (Decimal(price) / qty).quantize(Decimal("0.01"))


def comparable(unit_a: str, unit_b: str) -> bool:
    """Two packagings are comparable if they share a base unit."""
    _, base_a = normalize_unit(unit_a)
    _, base_b = normalize_unit(unit_b)
    return bool(base_a) and base_a == base_b


_NAME_UNIT_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(кг|г|л|мл|м2|м²|м3|м³|шт)(?![а-яa-z])", re.IGNORECASE
)


def unit_from_name(name: str, default: str = "1 шт") -> str:
    """'Наливной пол ВОЛМА 25 кг' -> '25 кг' (packaging is often only in the name)."""
    match = _NAME_UNIT_RE.search(name or "")
    if not match:
        return default
    return f"{match.group(1)} {match.group(2).lower()}"
