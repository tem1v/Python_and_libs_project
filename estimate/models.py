from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse


class ShoppingList(models.Model):
    """Working list of materials to buy; archived copies keep saved totals."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="shopping_lists", verbose_name="пользователь"
    )
    name = models.CharField("название", max_length=120, default="Моя смета")
    is_archived = models.BooleanField("в архиве", default=False)
    created_at = models.DateTimeField("создана", auto_now_add=True)
    updated_at = models.DateTimeField("изменена", auto_now=True)
    saved_total = models.DecimalField(
        "итог при сохранении, ₽", max_digits=14, decimal_places=2, null=True, blank=True
    )
    saved_savings = models.DecimalField(
        "экономия при сохранении, ₽", max_digits=14, decimal_places=2, null=True, blank=True
    )
    saved_at = models.DateTimeField("сохранена", null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "смета"
        verbose_name_plural = "сметы"
        constraints = [
            models.UniqueConstraint(
                fields=["user"], condition=Q(is_archived=False), name="uniq_active_list_per_user"
            )
        ]

    def __str__(self):
        return f"{self.user}: {self.name}"

    def get_absolute_url(self):
        return reverse("estimate:detail", args=[self.pk])

    @classmethod
    def get_active(cls, user) -> "ShoppingList":
        lst, _ = cls.objects.get_or_create(user=user, is_archived=False)
        return lst


class ShoppingListItem(models.Model):
    shopping_list = models.ForeignKey(
        ShoppingList, on_delete=models.CASCADE, related_name="items", verbose_name="смета"
    )
    product = models.ForeignKey(
        "catalog.Product", on_delete=models.CASCADE, related_name="estimate_items", verbose_name="товар"
    )
    # quantity in the product's packaging units (e.g. 10 bags of 25 kg)
    quantity = models.DecimalField(
        "количество", max_digits=12, decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    fixed_store = models.ForeignKey(
        "catalog.Store", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="estimated_items", verbose_name="выбранный магазин",
    )
    created_at = models.DateTimeField("добавлено", auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "позиция сметы"
        verbose_name_plural = "позиции сметы"
        constraints = [
            models.UniqueConstraint(fields=["shopping_list", "product"], name="uniq_list_product"),
            models.CheckConstraint(check=Q(quantity__gt=0), name="estimate_quantity_positive"),
        ]

    def __str__(self):
        return f"{self.product} × {self.quantity}"
