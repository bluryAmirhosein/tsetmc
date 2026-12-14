import json

from django.core.management.base import BaseCommand, CommandError

from apps.market_data.exceptions import TsetmcError
from apps.market_data.services import archive_end_of_day


class Command(BaseCommand):
    help = "Fetch a fresh snapshot and store it as the end-of-day data."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Overwrite the archive of today even if it already exists.",
        )

    def handle(self, *args, **options):
        try:
            summary = archive_end_of_day(force=options["force"])
        except TsetmcError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(summary, indent=2))