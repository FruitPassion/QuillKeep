from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils.translation import gettext as _

from core.visibility import VIS_PRIVATE, VIS_PUBLIC
from exchange.markdown_import import RENAME, SKIP, page_at, plan_import, run_import
from exchange.sources import ImportProblem, Vault
from setup.modules import EXCHANGE, is_enabled


class Command(BaseCommand):
    help = (
        "Import an Obsidian vault, or any folder of Markdown files (a folder, or a ZIP "
        "archive of one), as pages."
    )

    def add_arguments(self, parser):
        parser.add_argument("source", help="The folder, or the .zip file, to import.")
        parser.add_argument(
            "--under",
            default="",
            help="Address of the page to import under (such as world/places). "
            "Default: the top of the wiki.",
        )
        parser.add_argument(
            "--visibility",
            choices=[VIS_PRIVATE, VIS_PUBLIC],
            default=VIS_PRIVATE,
            help="Who can read the pages (default: only those who may edit the wiki).",
        )
        parser.add_argument(
            "--on-conflict",
            choices=[SKIP, RENAME],
            default=SKIP,
            help="When a page already has the address: skip the note (default), or import "
            "it under another address.",
        )
        parser.add_argument(
            "--user", help="Username to credit the first version of the pages to."
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Say what would be imported and change nothing.",
        )

    def handle(self, *args, **options):
        if not is_enabled(EXCHANGE):
            raise CommandError(
                _("Import is turned off (ENABLE_EXCHANGE, or Instance settings).")
            )
        source = Path(options["source"])
        try:
            vault = (
                Vault.from_folder(source)
                if source.is_dir()
                else Vault.from_zip(source)
                if source.is_file()
                else Vault.from_folder(source)  # says that it is not a folder
            )
            plan = plan_import(
                vault,
                parent=page_at(options["under"]),
                visibility=options["visibility"],
                on_conflict=options["on_conflict"],
            )
        except ImportProblem as problem:
            raise CommandError(str(problem)) from None
        user = None
        if options["user"]:
            user = get_user_model().objects.filter(username=options["user"]).first()
            if user is None:
                raise CommandError(
                    _("There is no user called %(name)s.") % {"name": options["user"]}
                )

        out = self.stdout.write
        out(
            _("%(pages)d pages, %(folders)d folders, %(images)d images.")
            % {
                "pages": plan.new_pages,
                "folders": plan.new_folders,
                "images": len(plan.images),
            }
        )
        for conflict in plan.skipped:
            out(
                _("Not imported, the address is taken: %(title)s (%(slug)s)")
                % {"title": conflict.title, "slug": conflict.slug}
            )
        for conflict in plan.renamed:
            out(
                _("Under another address: %(title)s (%(slug)s)")
                % {"title": conflict.title, "slug": conflict.slug}
            )
        for name, times in plan.unresolved.most_common():
            out(
                _("Link that leads nowhere: %(name)s (%(times)d)")
                % {"name": name, "times": times}
            )
        for warning in plan.warnings:
            out(warning)
        if options["dry_run"]:
            out(self.style.WARNING(_("Dry run: nothing was imported.")))
            return
        try:
            result = run_import(vault, plan, user)
        except ImportProblem as problem:
            raise CommandError(str(problem)) from None
        for warning in result.warnings[len(plan.warnings) :]:
            out(warning)
        out(
            self.style.SUCCESS(
                _(
                    "Imported %(pages)d pages, %(folders)d folders and %(images)d images."
                )
                % {
                    "pages": result.pages,
                    "folders": result.folders,
                    "images": result.images,
                }
            )
        )
