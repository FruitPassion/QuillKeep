import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import AllowedDiscordUser
from setup.languages import FALLBACK, server_language
from setup.models import InstanceSettings
from setup.services import discard_setup_token, get_setup_token


class Command(BaseCommand):
    help = (
        "Run at each start. Completes the setup without a browser when ADMIN_USERNAME and "
        "ADMIN_PASSWORD are set (ADMIN_EMAIL and ADMIN_DISCORD_ID are optional), recognises an instance that already "
        "has an administrator, or else prints how to open the setup screen."
    )

    def handle(self, *args, **options):
        row = InstanceSettings.load()
        if row.setup_completed_at:
            self.stdout.write("Instance already set up.")
            return

        User = get_user_model()
        if User.objects.filter(is_superuser=True).exists():
            # A superuser created by hand, or restored with a backup: nothing to ask.
            self._mark_done(row)
            self.stdout.write("Existing administrator found: setup marked as done.")
            return

        username = os.environ.get("ADMIN_USERNAME", "").strip()
        password = os.environ.get("ADMIN_PASSWORD", "")
        if username or password:
            if not (username and password):
                raise CommandError(
                    "ADMIN_USERNAME and ADMIN_PASSWORD must be set together."
                )
            with transaction.atomic():
                user = User.objects.create_superuser(
                    username=username,
                    email=os.environ.get("ADMIN_EMAIL", "").strip(),
                    password=password,
                )
                discord_id = os.environ.get("ADMIN_DISCORD_ID", "").strip()
                if discord_id:
                    # Lets the administrator sign in with Discord (see Allowed Discord users).
                    AllowedDiscordUser.objects.get_or_create(
                        discord_id=discord_id, defaults={"user": user}
                    )
                self._mark_done(row)
            self.stdout.write(f"Administrator '{username}' created: setup done.")
            return

        self._print_instructions()

    @staticmethod
    def _mark_done(row):
        # Nobody picks the language on this path: the server's own, else English.
        row.default_language = row.default_language or server_language() or FALLBACK
        row.setup_completed_at = timezone.now()
        row.save()
        discard_setup_token()

    def _print_instructions(self):
        rule = "=" * 72
        self.stdout.write(
            "\n".join(
                [
                    rule,
                    " This instance is not set up yet.",
                    f" Open {settings.SITE_URL}/setup/ and enter this setup token:",
                    "",
                    f"     {get_setup_token()}",
                    "",
                    " (or set ADMIN_USERNAME and ADMIN_PASSWORD to skip the screen)",
                    rule,
                ]
            )
        )
