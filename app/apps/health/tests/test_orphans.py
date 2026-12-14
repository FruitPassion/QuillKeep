from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from campaigns.models import Campaign, Session
from health.orphans import orphan_pages
from maps.models import Map, MapMarker
from pages.models import Page, Relation
from setup.models import InstanceSettings
from setup.services import get_instance_settings
from setup.tests.utils import InstanceTestCase, make_settings
from timeline.models import (
    Calendar,
    CalendarEntry,
    CalendarInstant,
    CalendarMonth,
    CalendarSpan,
)


def make(title, slug, parent=None, content="Some text.", **fields):
    return Page.objects.create(
        title=title, slug=slug, parent=parent, content_md=content, **fields
    )


def orphans():
    return [page.title for page in orphan_pages(get_instance_settings())]


def turn_off(field):
    row = InstanceSettings.objects.get(pk=1)
    setattr(row, field, False)
    row.save()


class OrphanTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.folder = make("Folder", "folder", content="")
        self.drakor = make("Drakor", "drakor", parent=self.folder)

    def session(self, content="", **fields):
        campaign, _created = Campaign.objects.get_or_create(title="Road", slug="road")
        return Session.objects.create(
            campaign=campaign, content_md=content, title="One", **fields
        )

    def entry(self, **fields):
        calendar = Calendar.objects.create(name="Reckoning", slug="reckoning")
        month = CalendarMonth.objects.create(
            calendar=calendar, order=1, name="Firstmonth", length_days=30
        )
        start = CalendarInstant.objects.create(
            calendar=calendar, year=1, month=month, day=1
        )
        span = CalendarSpan.objects.create(calendar=calendar, start=start)
        return CalendarEntry.objects.create(calendar=calendar, span=span, **fields)

    def test_listed_until_something_refers_to_it(self):
        self.assertEqual(orphans(), ["Drakor"])

    def test_link_of_another_page(self):
        make("Vael", "vael", content="[[Drakor]]")
        self.assertEqual(orphans(), ["Vael"])

    def test_relation_either_way(self):
        vael = make("Vael", "vael")
        for source, target in ((vael, self.drakor), (self.drakor, vael)):
            with self.subTest(source=source.title):
                Relation.objects.all().delete()
                Relation.objects.create(
                    source=source, target=target, type=Relation.Type.ALLY
                )
                self.assertEqual(orphans(), [])

    def test_session(self):
        for how in ("link", "entity"):
            with self.subTest(how=how):
                Session.objects.all().delete()
                session = self.session("[[Drakor]]" if how == "link" else "")
                if how == "entity":
                    session.entities.add(self.drakor)
                self.assertEqual(orphans(), [])
        turn_off("campaigns_enabled")
        self.assertEqual(orphans(), ["Drakor"])

    def test_map_marker(self):
        world = Map.objects.create(
            title="Veyra", slug="veyra", width_px=100, height_px=100
        )
        MapMarker.objects.create(map=world, x=1, y=1, title="Lair", page=self.drakor)
        self.assertEqual(orphans(), [])
        turn_off("maps_enabled")
        self.assertEqual(orphans(), ["Drakor"])

    def test_calendar_entry_page(self):
        self.entry(title="Fall", page=self.drakor)
        self.assertEqual(orphans(), [])
        turn_off("calendar_enabled")
        self.assertEqual(orphans(), ["Drakor"])

    def test_calendar_entry_description(self):
        self.entry(title="Fall", description_md="[[Drakor]] falls.")
        self.assertEqual(orphans(), [])

    def test_what_does_not_count(self):
        self.drakor.content_md = "[[Drakor]] talks to himself."
        self.drakor.save()
        make("Draft", "draft", content="[[Drakor]]", is_published=False)
        make("Secret", "secret", content=":::gm\n[[Drakor]]\n:::\nText.")
        self.assertEqual(orphans(), ["Drakor", "Secret"])

    def test_never_listed(self):
        make("Home", "home")
        draft = make("Draft", "draft", is_published=False)
        make("Under a draft", "under", parent=draft)
        self.assertEqual(orphans(), ["Drakor"])

    def test_queries_do_not_grow_with_the_pages(self):
        config = get_instance_settings()
        with CaptureQueriesContext(connection) as few:
            orphan_pages(config)
        for index in range(20):
            make(f"Page {index}", f"page-{index}", content=f"[[Page {index + 1}]]")
        with CaptureQueriesContext(connection) as many:
            orphan_pages(config)
        self.assertEqual(len(many), len(few))


class OrphanViewTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.drakor = make("Drakor", "drakor")
        self.url = reverse("health-orphan-pages")
        self.client.force_login(
            User.objects.create_superuser("gm", "gm@example.org", "x")
        )

    def test_list(self):
        change = reverse("admin:pages_page_change", args=[self.drakor.pk])
        response = self.client.get(self.url)
        self.assertContains(response, f'href="{change}#citing-mentions"')
        self.assertContains(self.client.get(reverse("admin:index")), self.url)

    def test_nothing_to_list(self):
        make("Vael", "vael", content="[[Drakor]]")
        Relation.objects.create(
            source=self.drakor,
            target=Page.objects.get(slug="vael"),
            type=Relation.Type.ALLY,
        )
        self.assertContains(
            self.client.get(self.url), "Every page is referenced somewhere."
        )

    def test_permissions_and_module(self):
        staff = User.objects.create_user("scribe", password="x", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(User.objects.create_user("reader", password="x"))
        self.assertEqual(self.client.get(self.url).status_code, 302)
        turn_off("health_enabled")
        self.client.force_login(User.objects.get(username="gm"))
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertNotContains(self.client.get(reverse("admin:index")), self.url)
