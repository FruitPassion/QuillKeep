import tempfile
from io import BytesIO, StringIO
from pathlib import Path
from unittest import mock
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.urls import reverse

from exchange import views
from exchange.tests.test_markdown_import import png
from pages.models import Page
from setup.tests.utils import InstanceTestCase, make_settings

User = get_user_model()


def archive(entries: dict[str, bytes], name="vault.zip") -> SimpleUploadedFile:
    out = BytesIO()
    with ZipFile(out, "w") as zipped:
        for path, data in entries.items():
            zipped.writestr(path, data)
    return SimpleUploadedFile(name, out.getvalue(), "application/zip")


class ExchangeCase(InstanceTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        override = override_settings(MEDIA_ROOT=folder.name, DATA_DIR=Path(folder.name))
        override.enable()
        cls.addClassCleanup(override.disable)

    def setUp(self):
        make_settings()
        self.root = User.objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(self.root)
        self.url = reverse("exchange-import")


class ImportScreenTests(ExchangeCase):
    FILES = {
        "Vault/Cities/Port.md": b"See [[Keep]]. ![[map.png]] [[Nobody]]",
        "Vault/Keep.md": b"A keep.",
        "Vault/map.png": png(),
    }

    def preview(self, **fields):
        return self.client.post(
            self.url,
            {
                "archive": archive(self.FILES),
                "visibility": "private",
                "on_conflict": "skip",
                **fields,
            },
        )

    def test_the_form_is_there(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'name="archive"')
        self.assertContains(response, 'name="visibility"')

    def test_the_preview_changes_nothing_and_says_what_would_happen(self):
        response = self.preview()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Page.objects.exists())
        plan = response.context["plan"]
        self.assertEqual(
            (plan.new_pages, plan.new_folders, len(plan.images)), (2, 1, 1)
        )
        self.assertContains(response, "Nobody")
        self.assertContains(response, 'name="confirm"')

    def test_confirming_imports_what_was_shown(self):
        response = self.preview(under="")
        form = response.context["form"]
        self.assertTrue(form["token"].value())
        confirmed = self.client.post(
            self.url,
            {
                "token": form["token"].value(),
                "visibility": "public",
                "on_conflict": "skip",
                "under": "",
                "confirm": "1",
            },
        )
        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.context["result"].pages, 2)
        self.assertEqual(Page.objects.get(title="Port").visibility, "public")
        self.assertContains(confirmed, "Imported: 2 pages")
        # The kept archive is gone: the same request cannot import twice.
        again = self.client.post(
            self.url,
            {
                "token": form["token"].value(),
                "visibility": "public",
                "on_conflict": "skip",
                "confirm": "1",
            },
        )
        self.assertNotIn("result", again.context)
        self.assertEqual(Page.objects.filter(title="Port").count(), 1)

    def test_under_a_page(self):
        Page.objects.create(title="World", slug="world")
        response = self.preview(under="world")
        self.assertEqual(response.context["plan"].pages[0].path, "world/cities")
        self.assertEqual(
            self.preview(under="nowhere").context["form"].errors.keys(), {"under"}
        )

    def test_what_is_not_an_archive_is_refused_politely(self):
        response = self.client.post(
            self.url,
            {
                "archive": SimpleUploadedFile("a.zip", b"nope"),
                "visibility": "private",
                "on_conflict": "skip",
            },
        )
        self.assertContains(response, "not a ZIP archive")
        self.assertFalse(Page.objects.exists())

    def test_no_file_no_preview(self):
        response = self.client.post(
            self.url, {"visibility": "private", "on_conflict": "skip"}
        )
        self.assertContains(response, "Choose the archive")

    def test_a_token_cannot_reach_another_file(self):
        for token in ("../../etc/passwd", "x" * 32, "0" * 32):
            response = self.client.post(
                self.url,
                {
                    "token": token,
                    "visibility": "private",
                    "on_conflict": "skip",
                    "confirm": "1",
                },
            )
            self.assertContains(response, "no longer there")

    def test_the_archive_of_someone_else_is_not_theirs(self):
        token = self.preview().context["form"]["token"].value()
        other = User.objects.create_superuser("other", "o@example.com", "pw")
        self.client.force_login(other)
        response = self.client.post(
            self.url,
            {
                "token": token,
                "visibility": "private",
                "on_conflict": "skip",
                "confirm": "1",
            },
        )
        self.assertContains(response, "no longer there")
        self.assertFalse(Page.objects.exists())

    def test_old_archives_are_forgotten(self):
        self.preview()
        kept = list(views._folder().glob("*.zip"))
        self.assertEqual(len(kept), 1)
        import os
        import time

        old = time.time() - views.KEEP_SECONDS - 10
        os.utime(kept[0], (old, old))
        self.preview()
        self.assertEqual(len(list(views._folder().glob("*.zip"))), 1)
        self.assertNotIn(kept[0], list(views._folder().glob("*.zip")))

    def test_an_account_keeps_one_archive_at_a_time(self):
        other = get_user_model().objects.create_user("other", "o@example.com", "pw")
        theirs = views._kept(other, "a" * 32)
        theirs.write_bytes(b"PK")
        self.addCleanup(
            theirs.unlink, missing_ok=True
        )  # the folder is shared by the tests
        self.preview()
        self.preview()
        mine = list(views._folder().glob(f"{self.root.pk}-*.zip"))
        self.assertEqual(len(mine), 1)
        self.assertTrue(theirs.exists())  # nobody else's is touched

    def test_whoever_may_not_add_pages_may_not_import(self):
        staff = User.objects.create_user("staff", "s@example.com", "pw", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        response = self.client.post(self.url, {"archive": archive(self.FILES)})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Page.objects.exists())

    def test_a_visitor_is_sent_to_sign_in(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)


class CommandTests(ExchangeCase):
    def run_command(self, *args):
        out = StringIO()
        call_command("import_markdown", *args, stdout=out)
        return out.getvalue()

    def make_folder(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        Path(folder.name, "Cities").mkdir()
        Path(folder.name, "Cities", "Port.md").write_text("Port [[Nobody]]")
        Path(folder.name, ".obsidian").mkdir()
        Path(folder.name, ".obsidian", "x.md").write_text("x")
        return folder.name

    def test_imports_a_folder(self):
        output = self.run_command(self.make_folder())
        self.assertEqual(Page.objects.count(), 2)
        self.assertIn("Imported 1 pages, 1 folders", output)
        self.assertIn("Nobody", output)

    def test_a_dry_run_changes_nothing(self):
        output = self.run_command(self.make_folder(), "--dry-run")
        self.assertFalse(Page.objects.exists())
        self.assertIn("1 pages, 1 folders", output)

    def test_imports_an_archive_under_a_page_and_credits_a_user(self):
        Page.objects.create(title="World", slug="world")
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "vault.zip")
            file.write_bytes(archive({"A.md": b"x"}).read())
            self.run_command(
                str(file),
                "--under",
                "world",
                "--user",
                "root",
                "--visibility",
                "public",
            )
        page = Page.objects.get(slug="a")
        self.assertEqual((page.parent.slug, page.visibility), ("world", "public"))
        self.assertEqual(page.revisions.get().author, self.root)

    def test_what_cannot_be_done_is_said(self):
        folder = self.make_folder()
        with self.assertRaisesMessage(CommandError, "no user called nobody"):
            self.run_command(folder, "--user", "nobody")
        with self.assertRaisesMessage(CommandError, "no page at"):
            self.run_command(folder, "--under", "nowhere")
        with self.assertRaisesMessage(CommandError, "not a folder"):
            self.run_command("/does/not/exist")
        self.assertFalse(Page.objects.exists())

    def test_the_command_obeys_the_module_switch(self):
        make_settings(exchange_enabled=False)
        with self.assertRaisesMessage(CommandError, "turned off"):
            self.run_command(self.make_folder())


class WebLimitTests(ExchangeCase):
    def post(self, **fields):
        return self.client.post(
            self.url,
            {
                "visibility": "private",
                "on_conflict": "skip",
                **fields,
            },
        )

    def test_a_vault_that_is_too_large_is_previewed_but_not_imported_from_here(self):
        with mock.patch.object(views, "MAX_WEB_PAGES", 1):
            response = self.post(archive=archive({"A.md": b"x", "B.md": b"x"}))
            self.assertContains(response, "import_markdown command")
            self.assertNotContains(response, "Import now")
            token = response.context["form"]["token"].value()
            forced = self.post(token=token, confirm="1")
        self.assertContains(forced, "import_markdown command")
        self.assertFalse(Page.objects.exists())

    def test_a_vault_with_too_many_images_is_not_imported_from_here(self):
        files = {"A.md": b"![[a.png]] ![[b.png]]", "a.png": png(), "b.png": png()}
        with mock.patch.object(views, "MAX_WEB_IMAGES", 1):
            response = self.post(archive=archive(files))
            self.assertContains(response, "import_markdown command")
            self.assertNotContains(response, "Import now")
            token = response.context["form"]["token"].value()
            forced = self.post(token=token, confirm="1")
        self.assertContains(forced, "import_markdown command")
        self.assertFalse(Page.objects.exists())

    def test_the_largest_archive_is_the_one_the_gateway_lets_through(self):
        self.assertEqual(views.MAX_ARCHIVE_BYTES, 20 * 1024 * 1024)
