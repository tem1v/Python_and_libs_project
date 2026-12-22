from django.core.management.base import BaseCommand

from favorites.notifications import notify_price_drops


class Command(BaseCommand):
    help = "Email users about price drops on their favorites"

    def add_arguments(self, parser):
        parser.add_argument("--threshold", type=float, help="min drop in percent")

    def handle(self, *args, **options):
        sent = notify_price_drops(options["threshold"])
        self.stdout.write(self.style.SUCCESS(f"Price drop emails sent: {sent}"))
