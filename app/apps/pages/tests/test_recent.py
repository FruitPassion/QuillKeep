from datetime import timedelta
from importlib import import_module

from django.apps import apps
from django.contrib.auth.models import User
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from core.visibility import VIS_PRIVATE
from multilingual.services import store
from pages import history
from pages.models import Page, Tag
from pages.recent import recent_pages
from setup.tests.utils import InstanceTestCase, make_settings


def make(title, parent=None, content="Some text.", **fields):
    page = Page.objects.create(
        title=title,
        slug=title.lower().replace(" ", "-"),
        parent=parent,
        content_md=content,
        **fields,
    )
    history.record(page.pk)  # as the admin does
    return page


def edit(page, **fields):
    """What the admin does when a page is saved."""
    history.keep_current(page.pk)
    for name, value in fields.items():
        setattr(page, name, value)
    page.save()
    history.record(page.pk)
    page.refresh_from_db()


def lists(user=None):
    from django.contrib.auth.models import AnonymousUser

    home = Page.objects.get(slug="home", parent=None)
    new, updated = recent_pages(user or AnonymousUser(), home)
    return [p.title for p in new], [p.title for p in updated]


def age(page, days):
    """As if the page had been published ``days`` ago."""
    then = timezone.now() - timedelta(days=days)
    Page.objects.filter(pk=page.pk).update(published_at=then)
    page.refresh_from_db()


class RecentPagesTests(InstanceTestCase):
    def setUp(self):
        make_settings(show_recent_pages=True)
        self.home = make("Home")

    def old_pages(self, count):
        """``count`` pages published long ago, the last one the latest."""
        pages = []
        for index in range(count):
            page = make(f"Old {index}")
            age(page, 100 - index)
            pages.append(page)
        return pages

    def test_new_pages_latest_first(self):
        self.old_pages(7)
        self.assertEqual(lists()[0], ["Old 6", "Old 5", "Old 4", "Old 3", "Old 2"])

    def test_rewritten_pages(self):
        pages = self.old_pages(8)
        edit(pages[0], content_md="Rewritten.")
        edit(pages[1], title="Renamed")
        self.assertEqual(lists()[1], ["Renamed", "Old 0"])

    def test_a_new_page_is_not_listed_twice(self):
        page = make("Fresh")
        edit(page, content_md="Rewritten.")
        self.assertEqual(lists(), (["Fresh"], []))

    def test_what_is_not_a_change_of_the_text(self):
        page = self.old_pages(6)[0]
        folder = make("Folder", content="")
        edit(page)  # saved without a change
        edit(page, parent=folder)
        page.tags.add(Tag.objects.create(name="Old", slug="old"))
        edit(page, content_md="Some text.\n\n:::gm Secret\nHe lies.\n:::\n")
        edit(page, content_md="Some text.\r\n\r\n")
        self.assertIsNone(page.text_changed_at)
        self.assertEqual(lists()[1], [])

    def test_a_translation_is_a_change(self):
        page = self.old_pages(6)[0]
        history.keep_current(page.pk)
        store(page, "fr", {"title": "Vieux"})
        history.record(page.pk)
        self.assertEqual(lists()[1], ["Old 0"])

    def test_a_draft_is_new_when_it_is_published(self):
        self.old_pages(5)
        draft = make("Draft", is_published=False)
        Page.objects.filter(pk=draft.pk).update(
            created_at=timezone.now() - timedelta(days=200)
        )
        edit(draft, content_md="Still being written.")
        self.assertNotIn("Draft", sum(lists(), []))
        edit(draft, is_published=True)
        self.assertEqual(lists()[0][0], "Draft")
        self.assertEqual(lists()[1], [])  # its first words were read by nobody
        first = draft.published_at
        edit(draft, is_published=False)
        edit(draft, is_published=True)
        self.assertEqual(draft.published_at, first)

    def test_never_listed(self):
        make("Folder", content="")
        draft = make("Draft", is_published=False)
        make("Under a draft", parent=draft)
        edit(self.home, content_md="Welcome again.")
        self.assertEqual(lists(), ([], []))

    def test_rights(self):
        make("Open")
        make("Secret", visibility=VIS_PRIVATE)
        self.assertEqual(lists()[0], ["Open"])
        staff = User.objects.create_user("gm", password="x", is_staff=True)
        self.assertEqual(lists(staff)[0], ["Secret", "Open"])

    def test_queries_do_not_grow_with_the_pages(self):
        lists()
        with CaptureQueriesContext(connection) as few:
            lists()
        self.old_pages(30)
        lists()  # the rights of the new pages are computed once
        with CaptureQueriesContext(connection) as many:
            lists()
        self.assertLessEqual(len(many), len(few) + 1)

    def test_migration_fills_the_dates(self):
        page = make("Vael")
        edit(page, content_md="Rewritten.")
        quiet = make("Quiet")
        edit(quiet, content_md="Some text.\n\n:::gm\nSecret\n:::\n")
        Page.objects.update(published_at=None, text_changed_at=None)
        migration = import_module("pages.migrations.0011_fill_recent_dates")
        migration.fill(apps, None)
        page.refresh_from_db()
        quiet.refresh_from_db()
        self.assertEqual(page.published_at, page.created_at)
        self.assertIsNotNone(page.text_changed_at)
        self.assertIsNone(quiet.text_changed_at)


class HomePageTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.home = make("Home")
        make("Vael")

    def test_off_by_default(self):
        self.assertNotContains(self.client.get("/"), "recent-pages")

    def test_on(self):
        make_settings(show_recent_pages=True)
        response = self.client.get("/")
        self.assertContains(response, "New pages")
        self.assertContains(response, 'href="/vael/"')
        self.assertNotContains(response, "Recent updates")  # nothing to show
        self.assertNotContains(self.client.get("/vael/"), "recent-pages")

    def test_home_that_is_a_folder(self):
        make_settings(show_recent_pages=True)
        edit(self.home, content_md="")
        self.assertContains(self.client.get("/"), "New pages")

    @override_settings(INSTANCE_OVERRIDES={"show_recent_pages": True})
    def test_the_environment_wins(self):
        self.assertContains(self.client.get("/"), "New pages")

    def test_setting_in_the_admin(self):
        self.client.force_login(
            User.objects.create_superuser("gm", "gm@example.org", "x")
        )
        url = reverse("admin:setup_instancesettings_change", args=[1])
        self.assertContains(self.client.get(url), "show_recent_pages")
