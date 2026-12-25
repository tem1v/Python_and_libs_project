"""Search for the same product in other stores.

Stores name one item differently ("Шпатлевка VETONIT LR+ 20кг" vs
"Шпатлевка полимерная Weber VETONIT LR финишная 20 кг"), so exact
``match_key`` matching misses them. Here we compare name words (Jaccard
similarity) and brand/model codes among products with the same packaging.
An admin can then merge the found products into one (catalog.services).
"""
import re
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Min

from analytics.services import price_per_unit

from .matching import normalize_name
from .models import Product
from .units import normalize_unit

STOPWORDS = {
    "для", "и", "с", "по", "в", "на", "из", "под", "без", "от", "до", "шт", "уп", "упак",
    "мешок", "ведро", "канистра", "банка", "лист", "рулон", "упаковка", "мм", "см", "кг", "л",
}
_TOKEN_RE = re.compile(r"[a-zа-я0-9]+")
_CYRILLIC_RE = re.compile(r"[а-я]+")
# packaging and dimensions are compared separately: "20 кг", "1200x900x12,5мм"
_DIMENSIONS_RE = re.compile(r"\d+(?:[.,]\d+)?(?:\s*[xх×*]\s*\d+(?:[.,]\d+)?)+\s*(?:мм|см|м)?")
_QUANTITY_RE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:кг|гр|г|мл|л|мм|см|м2|м3|м²|м³|м|шт)(?![а-яa-z])")
# store article numbers ("1001468989", "39300-09") are not model codes and must not
# prevent matching the same item described differently in another store
_ARTICLE_RE = re.compile(r"(?<!\d)\d{5,}(?:\s*[-/]\s*\d{1,4})?(?!\d)")
_CODE_RE = re.compile(r"[a-z0-9]")
# unit_from_name() / MaxidomParser use "1 шт" when packaging is not stated;
# in that case packaging cannot be used to reject a candidate
_UNKNOWN_PACKAGING = "1 шт"


def name_tokens(name: str) -> set[str]:
    text = normalize_name(name)
    text = _DIMENSIONS_RE.sub(" ", text)
    text = _QUANTITY_RE.sub(" ", text)
    text = _ARTICLE_RE.sub(" ", text)
    return {
        token
        for token in _TOKEN_RE.findall(text)
        if (len(token) >= 2 or token.isdigit()) and token not in STOPWORDS
    }


def code_tokens(tokens: set[str]) -> set[str]:
    """Brand and model tokens: Latin words and numbers (KNAUF, VETONIT, VH, 33, CM11)."""
    return {t for t in tokens if _CODE_RE.search(t)}


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _tokens_match(a: str, b: str) -> bool:
    """Exact token or the same Russian word in different grammatical forms.

    "оцинкованное" / "оцинкованной", "грунтовка" / "грунтовки", "шпатлевка" / "шпатлевочная".
    Latin brands and model codes are compared strictly so "VH" != "LR".
    """
    if a == b:
        return True
    if len(a) < 5 or len(b) < 5 or not (_CYRILLIC_RE.fullmatch(a) and _CYRILLIC_RE.fullmatch(b)):
        return False
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    stem = short[:-1] if len(short[:-1]) >= 4 else short[:-2]
    return len(stem) >= 4 and long.startswith(stem)


def _soft_jaccard(a: set, b: set) -> float:
    """Jaccard with fuzzy matching of Russian morphological forms."""
    matched, used = 0, set()
    for ta in a:
        for tb in b:
            if tb not in used and _tokens_match(ta, tb):
                matched += 1
                used.add(tb)
                break
    union = len(a) + len(b) - matched
    return matched / union if union else 0.0


def similarity(a: str, b: str) -> float:
    """0..1. Brand/model codes must agree, then words are compared.

    "VETONIT VH" vs "VETONIT LR" share the brand but not the model -> rejected.
    """
    ta, tb = name_tokens(a), name_tokens(b)
    if not ta or not tb:
        return 0.0
    words = _soft_jaccard(ta, tb)
    ca, cb = code_tokens(ta), code_tokens(tb)
    if ca and cb:
        codes = _soft_jaccard(ca, cb)
        if codes < 0.5 or words < 0.3:
            return 0.0  # same brand alone is not enough (KNAUF profile vs KNAUF panel)
        return round((codes + words) / 2, 2)
    return round(words, 2) if words >= 0.34 else 0.0


@dataclass
class SimilarProduct:
    product: Product
    score: int  # percent
    min_price: Decimal
    stores: list[str] = field(default_factory=list)
    price_per_unit: float | None = None
    base_unit: str = ""


def find_similar(product: Product, limit: int = 6, threshold: float = 0.45) -> list[SimilarProduct]:
    """Products from *other* stores that are probably the same item."""
    if not name_tokens(product.name):
        return []
    qty, base = normalize_unit(product.unit)
    own_stores = set(product.offers.values_list("store_id", flat=True))
    candidates = (
        Product.objects.exclude(pk=product.pk)
        .annotate(min_price=Min("offers__current_price"))
        .filter(min_price__isnull=False)
        .prefetch_related("offers__store")
    )
    unknown_pack = (product.unit or "").strip().lower() == _UNKNOWN_PACKAGING
    found = []
    for candidate in candidates:
        c_qty, c_base = normalize_unit(candidate.unit)
        c_unknown = (candidate.unit or "").strip().lower() == _UNKNOWN_PACKAGING
        if not (unknown_pack or c_unknown):
            if base and c_base and base != c_base:
                continue  # kg vs litres — not comparable
            if qty and c_qty and qty != c_qty:
                continue  # 25 kg vs 50 kg — different packaging
        offers = list(candidate.offers.all())
        if {o.store_id for o in offers} <= own_stores:
            continue  # same store — not interesting for comparison
        score = similarity(product.name, candidate.name)
        if score < threshold:
            continue
        found.append(
            SimilarProduct(
                product=candidate,
                score=round(score * 100),
                min_price=candidate.min_price,
                stores=sorted({o.store.name for o in offers}),
                price_per_unit=price_per_unit(candidate.min_price, c_qty),
                base_unit=Product.BASE_UNIT_LABELS.get(c_base, "") if c_qty else "",
            )
        )
    found.sort(key=lambda s: (-s.score, s.min_price))
    return found[:limit]
