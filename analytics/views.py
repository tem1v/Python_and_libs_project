from django.shortcuts import render

from catalog.models import PriceHistory, StoreProduct

from . import charts, services


def dashboard(request):
    offers = StoreProduct.objects.select_related("product__category", "store")
    df = services.category_dataframe(offers)
    history = PriceHistory.objects.select_related("store_product__product", "store_product__store")
    return render(
        request,
        "analytics/dashboard.html",
        {
            "category_stats": services.category_stats(df),
            "top_movers": services.top_movers(history),
            "distribution_chart": charts.category_distribution_chart(df),
            "histogram": charts.price_histogram(df),
            "summary": services.dashboard_summary(df),
        },
    )
