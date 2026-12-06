from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from setup import backup


class Command(BaseCommand):
    help = (
        "Replaces the database and the uploaded files by those of a backup. Stop the application "
        "first: the files are replaced under its feet otherwise."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "archive", type=Path, help="A .tar.gz made by the backup command."
        )
        parser.add_argument(
            "--yes",
            action="store_true",
            help="Confirms that the current data may be replaced.",
        )

    def handle(self, *args, archive, yes, **options):
        if not yes:
            raise CommandError(
                "This replaces everything the instance holds now (a copy of it is kept in "
                "DATA_DIR/backups/ first). Stop the application, then run it again with --yes."
            )
        try:
            safety = backup.restore_archive(archive)
        except (backup.BackupError, OSError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Restored from {archive}."))
        if safety:
            self.stdout.write(f"The data it replaced is kept in {safety}.")
        self.stdout.write("Start the application again.")
