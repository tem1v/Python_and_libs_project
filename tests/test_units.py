"""unittest-style tests (run by both `python -m unittest` and pytest)."""
import unittest
from decimal import Decimal

from catalog.matching import guess_category_slug, normalize_name
from catalog.units import comparable, normalize_unit, price_per_base_unit


class NormalizeUnitTests(unittest.TestCase):
    def test_kg(self):
        self.assertEqual(normalize_unit("мешок 50 кг"), (Decimal("50"), "kg"))

    def test_grams_to_kg(self):
        self.assertEqual(normalize_unit("500 г"), (Decimal("0.500"), "kg"))

    def test_liters_comma(self):
        self.assertEqual(normalize_unit("ведро 2,5 л"), (Decimal("2.5"), "l"))

    def test_square_meters(self):
        self.assertEqual(normalize_unit("упаковка 6 м2"), (Decimal("6"), "m2"))

    def test_sheet_and_roll(self):
        self.assertEqual(normalize_unit("1 лист"), (Decimal("1"), "pcs"))
        self.assertEqual(normalize_unit("2 рулон"), (Decimal("2"), "pcs"))
        self.assertEqual(normalize_unit("ведро 10 л"), (Decimal("10"), "l"))

    def test_word_only(self):
        self.assertEqual(normalize_unit("лист"), (Decimal("1"), "pcs"))

    def test_unknown(self):
        self.assertEqual(normalize_unit("упаковка"), (None, ""))
        self.assertEqual(normalize_unit(""), (None, ""))


class ComparisonTests(unittest.TestCase):
    def test_price_per_unit(self):
        self.assertEqual(price_per_base_unit(Decimal("500"), "мешок 25 кг"), Decimal("20.00"))

    def test_comparable(self):
        self.assertTrue(comparable("мешок 25 кг", "50 кг"))
        self.assertFalse(comparable("мешок 25 кг", "ведро 10 л"))


class MatchingTests(unittest.TestCase):
    def test_normalize_name(self):
        self.assertEqual(normalize_name("  Цемент «М500»  Д0 "), "цемент м500 д0")

    def test_guess_category(self):
        self.assertEqual(guess_category_slug("Гипсокартон ГКЛ"), "drywall")
        self.assertEqual(guess_category_slug("Непонятный товар"), "other")

    def test_guess_category_by_store_section(self):
        self.assertEqual(guess_category_slug("Клей для плитки CM11 25 кг"), "cement")
        self.assertEqual(guess_category_slug("ЦЕРЕЗИТ СЕ33 белый", hint="Стройматериалы / Затирки"), "cement")
        self.assertEqual(guess_category_slug("Пеноплэкс Комфорт", hint=""), "insulation")

    def test_no_false_positives(self):
        self.assertEqual(guess_category_slug("Смеситель для кухни"), "other")
        self.assertEqual(guess_category_slug("Растворитель 646 1 л"), "paint")


if __name__ == "__main__":
    unittest.main()
