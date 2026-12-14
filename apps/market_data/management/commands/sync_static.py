import json

from django.core.management.base import BaseCommand, CommandError

from apps.market_data.exceptions import TsetmcError
from apps.market_data.services import sync_static_data


class Command(BaseCommand):
    help = "Fetch the static data (all types) from TSETMC and cache it."

    def handle(self, *args, **options):
        try:
            summary = sync_static_data()
        except TsetmcError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(summary, indent=2, ensure_ascii=False))