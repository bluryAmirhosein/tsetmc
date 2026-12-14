import json

from django.core.management.base import BaseCommand, CommandError

from apps.market_data.exceptions import TsetmcError
from apps.market_data.services import sync_full_snapshot


class Command(BaseCommand):
    help = "Fetch a full market snapshot from TSETMC and store it in the cache."

    def handle(self, *args, **options):
        try:
            summary = sync_full_snapshot()
        except TsetmcError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(summary, indent=2))