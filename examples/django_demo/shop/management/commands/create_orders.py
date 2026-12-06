from decimal import Decimal

from django.core.management.base import BaseCommand

from shop.models import Order


class Command(BaseCommand):
    help = "Create N new test orders and print their ids (for tools/payme_check.py)."

    def add_arguments(self, parser):
        parser.add_argument("count", type=int, nargs="?", default=3)
        parser.add_argument("--amount", default="1000")

    def handle(self, count, amount, **_):
        ids = [Order.objects.create(title="Check", amount=Decimal(amount)).pk for _ in range(count)]
        self.stdout.write(",".join(map(str, ids)))
