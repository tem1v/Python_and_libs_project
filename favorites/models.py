from django.conf import settings
from django.db import models


class Favorite(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites"
    )
    product = models.ForeignKey(
        "catalog.Product", on_delete=models.CASCADE, related_name="favorited_by"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # minimal price among stores when the product was added
    price_at_add = models.DecimalField(
        "цена при добавлении, ₽", max_digits=12, decimal_places=2, null=True, blank=True
    )
    # price the user was last notified about (baseline for the next alert)
    last_notified_price = models.DecimalField(
        "цена в последнем уведомлении, ₽", max_digits=12, decimal_places=2, null=True, blank=True
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "избранное"
        verbose_name_plural = "избранное"
        constraints = [
            models.UniqueConstraint(fields=["user", "product"], name="uniq_user_product_favorite")
        ]

    def __str__(self):
        return f"{self.user} ♥ {self.product}"

    def current_min_price(self):
        from django.db.models import Min

        return self.product.offers.aggregate(p=Min("current_price"))["p"]
