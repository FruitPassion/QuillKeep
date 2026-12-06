from django.core.management.base import BaseCommand
from django.utils.translation import gettext_lazy as _

from pages import search


class Command(BaseCommand):
    help = _("Rebuild the search index from the pages.")

    def add_arguments(self, parser):
        # Kept for the entrypoint: the command never asks for a confirmation.
        parser.add_argument("--noinput", action="store_true", help=_("Do not ask."))

    def handle(self, *args, **options):
        total = search.rebuild()
        self.stdout.write(
            self.style.SUCCESS(_("{total} pages indexed.").format(total=total))
        )
