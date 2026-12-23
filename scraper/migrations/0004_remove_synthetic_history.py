"""One-off cleanup: earlier `seed_demo` backfilled synthetic price history for
ALL offers, real stores included. Remove history of real (non-demo) stores
recorded before that store was first scraped — it cannot be real data.
"""
from django.db import migrations
from django.db.models import Min


def remove_synthetic_history(apps, schema_editor):
    Store = apps.get_model("catalog", "Store")
    PriceHistory = apps.get_model("catalog", "PriceHistory")
    ScrapingLog = apps.get_model("scraper", "ScrapingLog")
    for store in Store.objects.exclude(parser_key__startswith="demo_"):
        first_scrape = ScrapingLog.objects.filter(store=store).aggregate(m=Min("started_at"))["m"]
        if first_scrape is None:
            continue
        PriceHistory.objects.filter(
            store_product__store=store, recorded_at__lt=first_scrape
        ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("scraper", "0003_scrapinglog_source_url"),
        ("catalog", "0004_product_pack_quantity"),
    ]

    operations = [migrations.RunPython(remove_synthetic_history, migrations.RunPython.noop)]
