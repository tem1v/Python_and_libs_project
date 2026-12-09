from django.db import migrations

CATEGORIES = [
    ("cement", "Цемент и сухие смеси"),
    ("bricks", "Кирпич и блоки"),
    ("lumber", "Пиломатериалы"),
    ("insulation", "Утеплители"),
    ("drywall", "Гипсокартон"),
    ("roofing", "Кровельные материалы"),
    ("paint", "Лакокрасочные материалы"),
    ("other", "Прочее"),
]


def create_categories(apps, schema_editor):
    Category = apps.get_model("catalog", "Category")
    for slug, name in CATEGORIES:
        Category.objects.get_or_create(slug=slug, defaults={"name": name})


def remove_categories(apps, schema_editor):
    Category = apps.get_model("catalog", "Category")
    Category.objects.filter(slug__in=[s for s, _ in CATEGORIES], products__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]

    operations = [migrations.RunPython(create_categories, remove_categories)]
