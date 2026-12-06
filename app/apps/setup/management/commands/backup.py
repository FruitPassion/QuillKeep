from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from setup import backup


class Command(BaseCommand):
    help = (
        "Makes a copy of the instance (database and uploaded files) in DATA_DIR/backups/ while it "
        "runs, and removes the oldest copies. Copy the file elsewhere: it is on the same disk."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--keep",
            type=int,
            default=None,
            help=f"How many copies to keep (default BACKUP_KEEP: {settings.BACKUP_KEEP}).",
        )

    def handle(self, *args, **options):
        if options["keep"] is not None and options["keep"] < 1:
            raise CommandError("--keep must be at least 1.")
        try:
            path = backup.create_backup(keep=options["keep"])
        except (backup.BackupError, OSError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            f"{path} ({backup.human_size(path.stat().st_size)}). "
            "It holds the accounts, the GM notes and the secret key: keep it private."
        )
