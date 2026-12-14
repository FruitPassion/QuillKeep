from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import SimpleTestCase
from django.urls import reverse

from core.models import MarkdownImage, MarkdownImageUsage
from core.utils.admin_helper import scan_revisions
from multilingual.services import store, texts_of
from notifications.models import ChangeLog
from pages import history
from pages.models import Page, PageRevision
from setup.tests.utils import InstanceTestCase, MultilingualTestCase


class HistoryMixin:
    def login_admin(self):
        self.user = get_user_model().objects.create_superuser(
            "root", "r@example.com", "pw"
        )
        self.client.force_login(self.user)

    def form_data(self, **extra):
        data = {
            "title": "A",
            "slug": "a",
            "type": "person",
            "visibility": "public",
            "is_published": "on",
            "show_in_nav": "on",
            "content_md": "The first text.",
            "relations_out-TOTAL_FORMS": "0",
            "relations_out-INITIAL_FORMS": "0",
            "relations_out-MIN_NUM_FORMS": "0",
            "relations_out-MAX_NUM_FORMS": "1000",
        }
        data.update(extra)
        return data

    def save(self, **extra):
        url = reverse("admin:pages_page_change", args=[self.page.pk])
        response = self.client.post(url, self.form_data(**extra))
        self.assertEqual(response.status_code, 302)

    def url(self, name, *args):
        return reverse(f"admin:pages_page_history{name}", args=[self.page.pk, *args])


class PageHistoryTests(HistoryMixin, InstanceTestCase):
    def setUp(self):
        super().setUp()
        self.login_admin()
        self.page = Page.objects.create(
            title="A", slug="a", content_md="The first text."
        )

    def test_an_edit_keeps_the_text_it_replaces(self):
        written_at = Page.objects.get(pk=self.page.pk).updated_at
        self.save(content_md="The second text.")
        new, old = PageRevision.objects.filter(page=self.page)
        self.assertEqual((old.content_md, old.author), ("The first text.", None))
        self.assertEqual(old.created_at, written_at)
        self.assertEqual((new.content_md, new.author), ("The second text.", self.user))

    def test_saving_without_a_change_adds_nothing(self):
        self.save(content_md="The first text.")
        self.save(content_md="The first text.\r\n")
        self.assertEqual(PageRevision.objects.count(), 1)

    def test_an_image_of_an_old_version_is_kept_as_long_as_the_page(self):
        image = MarkdownImage.objects.create(file="markdown_images/old.webp")
        Page.objects.filter(pk=self.page.pk).update(
            content_md="![](/media/markdown_images/old.webp)"
        )
        self.save(content_md="Without the picture.")
        self.assertTrue(MarkdownImage.objects.filter(pk=image.pk).exists())

        MarkdownImageUsage.objects.all().delete()
        self.assertEqual(scan_revisions(), 1)

        self.page.delete()
        self.assertFalse(MarkdownImage.objects.filter(pk=image.pk).exists())

    def test_a_new_page_starts_its_history(self):
        data = self.form_data(title="B", slug="b")
        response = self.client.post(reverse("admin:pages_page_add"), data)
        self.assertEqual(response.status_code, 302)
        revision = PageRevision.objects.get()
        self.assertEqual((revision.title, revision.author), ("B", self.user))

    def test_history_lists_versions_and_actions(self):
        response = self.client.get(self.url(""))
        self.assertContains(response, "No version yet")
        self.save(content_md="The second text.")
        response = self.client.get(self.url(""))
        self.assertEqual(len(response.context["revisions"]), 2)
        self.assertEqual(len(response.context["action_list"]), 1)
        old = PageRevision.objects.last()
        self.assertContains(response, self.url("_restore", old.pk))

    def test_compare_marks_the_words_and_escapes_the_text(self):
        self.save(content_md="The <script>second</script> text.")
        new, old = PageRevision.objects.all()
        url = self.url("_compare")
        for to in (new.pk, "current"):
            response = self.client.get(url, {"from": old.pk, "to": to})
            self.assertContains(response, "<del>first</del>")
            self.assertContains(response, "&lt;script&gt;")
            self.assertNotContains(response, "<script>second")
        # ticked the other way round: still from the older to the newer
        response = self.client.get(url, {"from": new.pk, "to": old.pk})
        self.assertContains(response, "<del>first</del>")

    def test_restore_asks_first_then_brings_the_text_back(self):
        self.save(title="Renamed", content_md="The second text.")
        old = PageRevision.objects.last()
        url = self.url("_restore", old.pk)

        self.assertContains(self.client.get(url), "<ins>first</ins>")
        self.page.refresh_from_db()
        self.assertEqual(self.page.title, "Renamed")

        self.assertRedirects(self.client.post(url), self.url(""))
        self.page.refresh_from_db()
        self.assertEqual(
            (self.page.title, self.page.content_md), ("A", "The first text.")
        )
        latest = PageRevision.objects.first()
        self.assertEqual((latest.restored_from, latest.author), (old, self.user))
        self.assertIn(
            "Restored", LogEntry.objects.order_by("-pk").first().change_message
        )
        self.assertEqual(ChangeLog.objects.count(), 2)

    def test_restore_needs_the_right_to_change_the_page(self):
        self.save(content_md="The second text.")
        old = PageRevision.objects.last()
        reader = get_user_model().objects.create_user("reader", is_staff=True)
        reader.user_permissions.add(Permission.objects.get(codename="view_page"))
        self.client.force_login(reader)

        self.assertNotContains(
            self.client.get(self.url("")), self.url("_restore", old.pk)
        )
        compare = self.client.get(self.url("_compare"), {"from": old.pk})
        self.assertEqual(compare.status_code, 200)
        self.assertEqual(
            self.client.post(self.url("_restore", old.pk)).status_code, 403
        )
        self.page.refresh_from_db()
        self.assertEqual(self.page.content_md, "The second text.")

    def test_no_history_without_any_right_on_pages(self):
        self.save(content_md="The second text.")
        old = PageRevision.objects.last()
        urls = [
            self.url(""),
            self.url("_compare") + f"?from={old.pk}",
            self.url("_restore", old.pk),
        ]
        self.client.force_login(
            get_user_model().objects.create_user("staff", is_staff=True)
        )
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.client.logout()
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 302, url)

    def test_the_version_of_another_page_is_refused(self):
        other = Page.objects.create(title="B", slug="b", content_md="Secret.")
        revision = history.record(other.pk)
        response = self.client.post(self.url("_restore", revision.pk))
        self.assertRedirects(response, self.url(""))
        response = self.client.get(self.url("_compare"), {"from": revision.pk})
        self.assertRedirects(response, self.url(""))
        self.page.refresh_from_db()
        self.assertEqual(self.page.content_md, "The first text.")


class TranslatedHistoryTests(HistoryMixin, MultilingualTestCase):
    def setUp(self):
        super().setUp()
        self.login_admin()
        self.page = Page.objects.create(
            title="A", slug="a", content_md="The first text."
        )
        store(self.page, "fr", {"content_md": "Le premier texte."})

    def test_a_translation_is_part_of_the_versions(self):
        self.save(tr_fr_content_md="Le second texte.")
        new, old = PageRevision.objects.all()
        self.assertEqual(old.translations["fr"]["content_md"], "Le premier texte.")
        self.assertEqual(new.translations["fr"]["content_md"], "Le second texte.")
        response = self.client.get(self.url("_compare"), {"from": old.pk})
        self.assertContains(response, "<ins>second</ins>")

    def test_an_image_of_an_old_translation_is_kept(self):
        image = MarkdownImage.objects.create(file="markdown_images/fr.webp")
        store(self.page, "fr", {"content_md": "![](/media/markdown_images/fr.webp)"})
        self.save(tr_fr_content_md="Sans image.")
        self.assertTrue(MarkdownImage.objects.filter(pk=image.pk).exists())

    def test_restore_brings_back_and_removes_translations(self):
        self.save(tr_fr_title="Un titre", tr_fr_content_md="Le second texte.")
        old = PageRevision.objects.last()
        self.client.post(self.url("_restore", old.pk))
        self.assertEqual(texts_of(self.page, "fr"), {"content_md": "Le premier texte."})


class DiffTests(SimpleTestCase):
    def test_nothing_changed(self):
        self.assertEqual(history.diff("a\nb", "a\r\nb\n"), [])

    def test_only_the_lines_around_a_change_are_shown(self):
        old = "\n".join(f"line {number}" for number in range(20))
        rows = history.diff(old, old.replace("line 10", "line ten"))
        kinds = [row["kind"] for row in rows]
        self.assertEqual(
            kinds,
            ["gap"] + ["context"] * 3 + ["del", "add"] + ["context"] * 3 + ["gap"],
        )
        self.assertIn("<del>10</del>", rows[4]["html"])

    def test_from_and_to_an_empty_text(self):
        self.assertEqual([r["kind"] for r in history.diff("", "a")], ["add"])
        self.assertEqual([r["kind"] for r in history.diff("a", "")], ["del"])
