from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Min
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from analytics.services import percent_change
from catalog.models import Product

from .models import Favorite


@login_required
def favorite_list(request):
    # only the owner's favorites are ever queried
    favorites = (
        Favorite.objects.filter(user=request.user)
        .select_related("product__category")
        .annotate(min_price=Min("product__offers__current_price"))
    )
    favorites = list(favorites)
    for fav in favorites:
        fav.change_pct = percent_change(fav.price_at_add, fav.min_price)
    drops = sum(1 for f in favorites if f.change_pct is not None and f.change_pct < 0)
    return render(request, "favorites/list.html", {"favorites": favorites, "drops": drops})


@login_required
@require_POST
def add(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    min_price = product.offers.aggregate(p=Min("current_price"))["p"]
    _, created = Favorite.objects.get_or_create(
        user=request.user,
        product=product,
        defaults={"price_at_add": min_price, "last_notified_price": min_price},
    )
    if created:
        messages.success(request, "Товар добавлен в избранное")
    return redirect(request.POST.get("next") or product.get_absolute_url())


@login_required
@require_POST
def remove(request, product_id):
    Favorite.objects.filter(user=request.user, product_id=product_id).delete()
    messages.info(request, "Товар удалён из избранного")
    return redirect(request.POST.get("next") or "favorites:list")
