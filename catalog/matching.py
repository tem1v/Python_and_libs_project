"""Helpers to match scraped offers to unified products."""
import re

CATEGORY_KEYWORDS = {
    "cement": ["цемент", "смесь", "штукатурк", "шпаклев", "шпатлев", "клей плиточ", "ровнител"],
    "bricks": ["кирпич", "блок", "газобетон", "пеноблок"],
    "lumber": ["доска", "брус", "фанер", "осп", "osb", "вагонк", "рейка"],
    "insulation": ["утеплител", "минват", "пенопласт", "пеноплэкс", "базальт", "xps"],
    "drywall": ["гипсокартон", "гкл", "гвл", "профиль"],
    "roofing": ["кровл", "черепиц", "профнастил", "ондулин", "рубероид", "металлочерепиц"],
    "paint": ["краск", "эмаль", "лак", "грунт", "морилк", "пропитк"],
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


def guess_category_slug(name: str) -> str:
    lowered = normalize_name(name)
    for slug, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in lowered for kw in keywords):
            return slug
    return "other"
