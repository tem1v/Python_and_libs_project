import csv
from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Max, Min, Q
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils import timezone

from analytics import charts, services as stats

from .matching import normalize_name
from .services import merge_products
from .similarity import find_similar
from .models import Category, PriceHistory, Product, StoreProduct

SORT_OPTIONS = {
    "name": "name",
    "-name": "-name",
    "price": "min_price",
    "-price": "-min_price",
    "unit_price": "unit_price",
}

PER_PAGE = 12


def home(request):
    latest = (
        StoreProduct.objects.select_related("product", "store")
        .order_by("-last_updated")[:8]
    )
    return render(
        request,
        "catalog/home.html",
        {
            "latest_offers": latest,
            "categories": Category.objects.annotate(n=Count("products")),
            "stats": {
                "products": Product.objects.count(),
                "offers": StoreProduct.objects.count(),
                "stores": StoreProduct.objects.values("store").distinct().count(),
                "categories": Category.objects.count(),
            },
        },
    )


def product_list(request):
    qs = Product.objects.select_related("category").annotate(
        min_price=Min("offers__current_price"),
        max_price=Max("offers__current_price"),
        offers_count=Count("offers"),
    ).annotate(
        # price per kg / l / m² / pcs, computed by the DB so it can be sorted and paginated
        unit_price=ExpressionWrapper(
            F("min_price") / F("pack_quantity"),
            output_field=DecimalField(max_digits=14, decimal_places=2),
        )
    )
    q = request.GET.get("q", "").strip()
    pack = request.GET.get("pack", "")
    category = request.GET.get("category", "")
    manufacturer = request.GET.get("manufacturer", "")
    sort = request.GET.get("sort", "name")

    if q:
        # every word must match, in any order: «наливной пол forman» finds
        # «пол наливной FORMAN 33». match_key is lower-cased in Python, so the
        # search is case-insensitive for Cyrillic even on SQLite.
        for word in normalize_name(q).split():
            qs = qs.filter(
                Q(name__icontains=word) | Q(manufacturer__icontains=word) | Q(match_key__contains=word)
            )
    if category:
        qs = qs.filter(category__slug=category)
    if manufacturer:
        qs = qs.filter(manufacturer__iexact=manufacturer)
    if pack in Product.BASE_UNIT_LABELS:
        qs = qs.filter(pack_unit=pack)
    order = SORT_OPTIONS.get(sort, "name")
    if order == "unit_price":
        qs = qs.order_by(F("unit_price").asc(nulls_last=True), "pk")
    else:
        qs = qs.order_by(order, "pk")

    manufacturers = (
        Product.objects.exclude(manufacturer="")
        .values_list("manufacturer", flat=True)
        .distinct()
        .order_by("manufacturer")
    )

    paginator = Paginator(qs, PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))

    params = request.GET.copy()
    params.pop("page", None)

    return render(
        request,
        "catalog/product_list.html",
        {
            "products": page_obj,
            "page_obj": page_obj,
            "total": paginator.count,
            "q": q,
            "category": category,
            "manufacturer": manufacturer,
            "sort": sort,
            "manufacturers": manufacturers,
            "querystring": params.urlencode(),
            "pack": pack,
            "pack_units": Product.BASE_UNIT_LABELS.items(),
        },
    )


def product_detail(request, pk):
    product = get_object_or_404(Product.objects.select_related("category"), pk=pk)
    offers = list(product.offers.select_related("store").order_by("current_price"))
    summary = stats.offer_summary([o.current_price for o in offers])

    qty, base_unit = product.unit_quantity
    for offer in offers:
        offer.price_per_unit = stats.price_per_unit(offer.current_price, qty)
        offer.base_unit = Product.BASE_UNIT_LABELS.get(base_unit, "") if qty is not None else ""

    try:
        days = max(1, min(int(request.GET.get("days", 30)), 3650))
    except ValueError:
        days = 30
    since = timezone.now() - timedelta(days=days)
    history = PriceHistory.objects.filter(
        store_product__product=product, recorded_at__gte=since
    ).select_related("store_product__store")
    df = stats.history_dataframe(history)

    is_favorite = (
        request.user.is_authenticated
        and request.user.favorites.filter(product=product).exists()
    )
    return render(
        request,
        "catalog/product_detail.html",
        {
            "product": product,
            "offers": offers,
            "summary": summary,
            "days": days,
            "history_stats": stats.history_stats(df),
            "history_chart": charts.price_history_chart(df),
            "stores_chart": charts.store_comparison_chart(offers),
            "is_favorite": is_favorite,
            "base_unit": Product.BASE_UNIT_LABELS.get(base_unit, "") if qty is not None else "",
            "similar": find_similar(product),
        },
    )


@staff_member_required
@require_POST
def product_merge(request, pk):
    """Admin: merge selected similar products into this one."""
    target = get_object_or_404(Product, pk=pk)
    ids = [int(i) for i in request.POST.getlist("merge") if i.isdigit()]
    merged = merge_products(target, Product.objects.filter(pk__in=ids))
    if merged:
        messages.success(request, f"Объединено товаров: {merged}. Теперь их предложения сравниваются здесь.")
    else:
        messages.warning(request, "Не выбрано ни одного товара для объединения")
    return redirect(target.get_absolute_url())


def product_history_csv(request, pk):
    product = get_object_or_404(Product, pk=pk)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="product_{pk}_history.csv"'
    writer = csv.writer(response)
    writer.writerow(["store", "price", "recorded_at", "url"])
    rows = PriceHistory.objects.filter(store_product__product=product).select_related(
        "store_product__store"
    ).order_by("recorded_at")
    for row in rows:
        writer.writerow(
            [row.store_product.store.name, row.price, row.recorded_at.isoformat(), row.store_product.url]
        )
    return response
