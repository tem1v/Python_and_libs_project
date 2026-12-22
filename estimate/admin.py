from django.contrib import admin

from .models import ShoppingList, ShoppingListItem


class ShoppingListItemInline(admin.TabularInline):
    model = ShoppingListItem
    extra = 0
    fields = ("product", "quantity", "fixed_store")


@admin.register(ShoppingList)
class ShoppingListAdmin(admin.ModelAdmin):
    list_display = ("user", "name", "is_archived", "saved_total", "saved_savings", "updated_at")
    list_filter = ("is_archived",)
    search_fields = ("user__username", "name")
    inlines = [ShoppingListItemInline]
