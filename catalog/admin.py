from django.contrib import admin, messages

from .models import Category, PriceHistory, Product, Store, StoreProduct


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


class StoreProductInline(admin.TabularInline):
    model = StoreProduct
    extra = 0
    fields = ("store", "current_price", "url", "in_stock", "last_updated")


@admin.action(description="Объединить выбранные товары в один")
def merge_products_action(modeladmin, request, queryset):
    from django.db.models import Count

    from .services import merge_products

    products = list(queryset.annotate(n=Count("offers")).order_by("-n", "pk"))
    if len(products) < 2:
        messages.warning(request, "Выберите минимум два товара")
        return
    target, sources = products[0], products[1:]
    merged = merge_products(target, sources)
    messages.success(request, f"Объединено в «{target}»: {merged}")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    actions = [merge_products_action]
    list_display = ("name", "category", "manufacturer", "unit", "is_verified")
    list_filter = ("category", "is_verified", "manufacturer")
    search_fields = ("name", "manufacturer")
    list_editable = ("is_verified",)
    inlines = [StoreProductInline]


@admin.action(description="Запустить парсинг выбранных магазинов")
def run_parsers_action(modeladmin, request, queryset):
    from scraper import runner

    keys = [s.parser_key for s in queryset if s.parser_key]
    if not keys:
        messages.warning(request, "У выбранных магазинов не задан парсер")
    elif runner.start_in_background(keys):
        messages.success(request, f"Парсинг запущен: {', '.join(keys)}")
    else:
        messages.warning(request, "Парсинг уже выполняется")


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = ("name", "website", "parser_key", "delivery_cost", "free_delivery_from", "is_active")
    list_editable = ("delivery_cost", "free_delivery_from", "is_active")
    actions = [run_parsers_action]


class PriceHistoryInline(admin.TabularInline):
    model = PriceHistory
    extra = 0
    readonly_fields = ("price", "recorded_at")


@admin.register(StoreProduct)
class StoreProductAdmin(admin.ModelAdmin):
    list_display = ("product", "store", "current_price", "in_stock", "last_updated")
    list_filter = ("store", "in_stock")
    search_fields = ("product__name", "url")
    inlines = [PriceHistoryInline]


@admin.register(PriceHistory)
class PriceHistoryAdmin(admin.ModelAdmin):
    list_display = ("store_product", "price", "recorded_at")
    list_filter = ("store_product__store",)
    date_hierarchy = "recorded_at"
