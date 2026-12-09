from django.contrib import admin

from .models import ScrapingLog


@admin.register(ScrapingLog)
class ScrapingLogAdmin(admin.ModelAdmin):
    list_display = (
        "parser_key", "store", "status", "items_found", "items_saved",
        "errors_count", "started_at", "finished_at",
    )
    list_filter = ("status", "parser_key", "store")
    readonly_fields = [f.name for f in ScrapingLog._meta.fields]

    def has_add_permission(self, request):
        return False
