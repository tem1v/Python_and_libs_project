from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Min
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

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
    return render(request, "favorites/list.html", {"favorites": favorites})


@login_required
@require_POST
def add(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    _, created = Favorite.objects.get_or_create(user=request.user, product=product)
    if created:
        messages.success(request, "Товар добавлен в избранное")
    return redirect(request.POST.get("next") or product.get_absolute_url())


@login_required
@require_POST
def remove(request, product_id):
    Favorite.objects.filter(user=request.user, product_id=product_id).delete()
    messages.info(request, "Товар удалён из избранного")
    return redirect(request.POST.get("next") or "favorites:list")
