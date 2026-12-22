"""Helpers to match scraped offers to unified products."""
import re

CATEGORY_KEYWORDS = {
    "cement": [
        "цемент", "смесь", "сухие смеси", "штукатурк", "шпаклев", "шпатлев", "клей плиточ", "плиточный клей",
        "клей для плитки", "ровнител", "наливной пол", "пол наливн", "затирк", "кладочн",
    ],
    "bricks": ["кирпич", "блок", "газобетон", "пеноблок"],
    "lumber": ["доска", "брус", "фанер", "осп", "osb", "вагонк", "рейка"],
    "insulation": [
        "утеплител", "минват", "пенопласт", "пеноплэкс", "базальт", "xps", "пенополистирол",
        "теплоизоляц", "шумоизоляц", "звукоизоляц",
    ],
    "drywall": ["гипсокартон", "гкл", "гвл", "профиль", "профил", "аквапанел", "подвес"],
    "roofing": ["кровл", "черепиц", "профнастил", "ондулин", "рубероид", "металлочерепиц"],
    "paint": ["краск", "эмаль", "лак", "грунт", "морилк", "пропитк", "колер", "растворител"],
}

DEFAULT_CATEGORIES = {
    "cement": "Цемент и сухие смеси",
    "bricks": "Кирпич и блоки",
    "lumber": "Пиломатериалы",
    "insulation": "Утеплители",
    "drywall": "Гипсокартон",
    "roofing": "Кровельные материалы",
    "paint": "Лакокрасочные материалы",
    "other": "Прочее",
}


def normalize_name(name: str) -> str:
    name = name.lower().replace("ё", "е").replace(" ", " ")
    name = re.sub(r"[\"'«»()\[\],]", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def guess_category_slug(name: str, hint: str = "") -> str:
    """Category by product name; ``hint`` is the store's own section name
    (e.g. "Стройматериалы / Затирки") and is used when the name says nothing."""
    for text in (name, hint):
        lowered = normalize_name(text or "")
        if not lowered:
            continue
        for slug, keywords in CATEGORY_KEYWORDS.items():
            if any(kw in lowered for kw in keywords):
                return slug
    return "other"
