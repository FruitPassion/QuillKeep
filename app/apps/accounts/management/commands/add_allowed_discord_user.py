from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.utils.translation import gettext_lazy as _

from accounts.models import AllowedDiscordUser


class Command(BaseCommand):
    help = _("Add a new AllowedDiscordUser by Discord ID")

    def add_arguments(self, parser):
        parser.add_argument(
            "discord_id", type=int, help=_("The Discord ID to be added")
        )

    def handle(self, *args, **options):
        discord_id = options["discord_id"]

        try:
            # Check if the Discord ID already exists
            if AllowedDiscordUser.objects.filter(discord_id=discord_id).exists():
                self.stdout.write(
                    self.style.WARNING(
                        _("Discord ID {discord_id} already exists.").format(
                            discord_id=discord_id
                        )
                    )
                )
                return

            user = User.objects.first()
            if not user:
                raise CommandError(
                    _("No User exists in the database. Please create a User first.")
                )
            # Create a new AllowedDiscordUser
            AllowedDiscordUser.objects.create(
                discord_id=discord_id, user=user, note=_("Added via management command")
            )
            self.stdout.write(
                self.style.SUCCESS(
                    _("Successfully added Discord ID {discord_id}.").format(
                        discord_id=discord_id
                    )
                )
            )

        except Exception as e:
            raise CommandError(
                _("Error adding Discord ID {discord_id}: {error}").format(
                    discord_id=discord_id, error=e
                )
            )
