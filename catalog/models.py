from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse

from .units import normalize_unit

CURRENCY = "RUB"


class Category(models.Model):
    name = models.CharField("название", max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField("описание", blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "категория"
        verbose_name_plural = "категории"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:product_list") + f"?category={self.slug}"


class Product(models.Model):
    """Unified product; one product may have offers in several stores."""

    name = models.CharField("название", max_length=255)
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products", verbose_name="категория"
    )
    manufacturer = models.CharField("производитель", max_length=120, blank=True)
    unit = models.CharField("фасовка / единица", max_length=60, blank=True)
    # packaging normalized to a base unit ("мешок 25 кг" -> 25, "kg"), filled on save;
    # lets the DB sort products by price per kg / l / m² / pcs
    pack_quantity = models.DecimalField(
        "количество в базовых единицах", max_digits=12, decimal_places=3, null=True, blank=True, editable=False
    )
    pack_unit = models.CharField("базовая единица", max_length=5, blank=True, editable=False)
    specifications = models.JSONField("характеристики", default=dict, blank=True)
    # key used to match offers from different stores to this product
    match_key = models.CharField(max_length=400, unique=True, editable=False)
    is_verified = models.BooleanField(
        "проверен", default=False, help_text="Снимите, если сопоставление требует ручной проверки"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "товар"
        verbose_name_plural = "товары"
        indexes = [models.Index(fields=["name"]), models.Index(fields=["manufacturer"])]

    def __str__(self):
        return f"{self.name} ({self.unit})" if self.unit else self.name

    def get_absolute_url(self):
        return reverse("catalog:product_detail", args=[self.pk])

    @staticmethod
    def build_match_key(name: str, manufacturer: str = "", unit: str = "") -> str:
        from .matching import normalize_name

        qty, base = normalize_unit(unit)
        unit_part = f"{qty.normalize()}{base}" if qty is not None else unit.strip().lower()
        return "|".join([normalize_name(name), manufacturer.strip().lower(), unit_part])

    def save(self, *args, **kwargs):
        if not self.match_key:
            self.match_key = self.build_match_key(self.name, self.manufacturer, self.unit)
        self.pack_quantity, self.pack_unit = normalize_unit(self.unit)
        if self.pack_quantity is not None and self.pack_quantity <= 0:
            self.pack_quantity, self.pack_unit = None, ""
        if kwargs.get("update_fields") is not None and "unit" in kwargs["update_fields"]:
            kwargs["update_fields"] = {*kwargs["update_fields"], "pack_quantity", "pack_unit"}
        super().save(*args, **kwargs)

    BASE_UNIT_LABELS = {"kg": "кг", "l": "л", "m2": "м²", "m3": "м³", "m": "м", "pcs": "шт"}

    @property
    def pack_unit_label(self) -> str:
        return self.BASE_UNIT_LABELS.get(self.pack_unit, "")

    @property
    def unit_quantity(self):
        return normalize_unit(self.unit)


class Store(models.Model):
    name = models.CharField("название", max_length=120, unique=True)
    website = models.URLField("сайт")
    parser_key = models.CharField(
        "ключ парсера", max_length=50, blank=True, help_text="Ключ из scraper.parsers.REGISTRY"
    )
    delivery_cost = models.DecimalField(
        "доставка, ₽", max_digits=10, decimal_places=2, default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    free_delivery_from = models.DecimalField(
        "бесплатная доставка от, ₽", max_digits=12, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    delivery_days = models.PositiveSmallIntegerField("срок доставки, дней", null=True, blank=True)
    is_active = models.BooleanField("активен", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "магазин"
        verbose_name_plural = "магазины"

    def __str__(self):
        return self.name


class StoreProduct(models.Model):
    """Offer of a product in a concrete store."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="offers", verbose_name="товар"
    )
    store = models.ForeignKey(
        Store, on_delete=models.CASCADE, related_name="offers", verbose_name="магазин"
    )
    url = models.URLField("ссылка", max_length=500)
    current_price = models.DecimalField(
        "текущая цена, ₽",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    in_stock = models.BooleanField("в наличии", default=True)
    last_updated = models.DateTimeField("обновлено")

    class Meta:
        ordering = ["current_price"]
        verbose_name = "предложение магазина"
        verbose_name_plural = "предложения магазинов"
        constraints = [
            models.UniqueConstraint(fields=["store", "url"], name="uniq_store_url"),
            models.CheckConstraint(
                check=models.Q(current_price__gt=0), name="storeproduct_price_positive"
            ),
        ]

    def __str__(self):
        return f"{self.store}: {self.product} — {self.current_price} ₽"


class PriceHistory(models.Model):
    store_product = models.ForeignKey(
        StoreProduct, on_delete=models.CASCADE, related_name="history", verbose_name="предложение"
    )
    price = models.DecimalField("цена, ₽", max_digits=12, decimal_places=2)
    recorded_at = models.DateTimeField("дата", db_index=True)

    class Meta:
        ordering = ["-recorded_at"]
        verbose_name = "запись истории цены"
        verbose_name_plural = "история цен"
        constraints = [
            models.CheckConstraint(check=models.Q(price__gt=0), name="pricehistory_price_positive"),
        ]

    def __str__(self):
        return f"{self.store_product_id}: {self.price} @ {self.recorded_at:%Y-%m-%d}"
