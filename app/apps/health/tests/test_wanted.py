from django.contrib.auth.models import Permission, User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from campaigns.models import Campaign, Session
from health.wanted import wanted_pages
from pages.models import Page, PageLink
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


def make(title, slug, parent=None, content=""):
    return Page.objects.create(
        title=title, slug=slug, parent=parent, content_md=content
    )


class WorldTestCase(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.campaign = Campaign.objects.create(title="Hidden Road", slug="road")
        self.calendar = Calendar.objects.create(name="Reckoning", slug="reckoning")
        self.month = CalendarMonth.objects.create(
            calendar=self.calendar, order=1, name="Firstmonth", length_days=30
        )

    def session(self, content, title="Meeting"):
        return Session.objects.create(
            campaign=self.campaign, title=title, content_md=content
        )

    def entry(self, description, title="Siege"):
        start = CalendarInstant.objects.create(
            calendar=self.calendar, year=1, month=self.month, day=1
        )
        span = CalendarSpan.objects.create(calendar=self.calendar, start=start)
        return CalendarEntry.objects.create(
            calendar=self.calendar, span=span, title=title, description_md=description
        )

    def wanted(self):
        return wanted_pages(get_instance_settings())

    def summary(self):
        return [(w.title, w.slug, len(w.sources)) for w in self.wanted()]

    def switch(self, **fields):
        row = InstanceSettings.objects.get(pk=1)
        for name, value in fields.items():
            setattr(row, name, value)
        row.save()


class CollectionTests(WorldTestCase):
    def test_the_ways_of_writing_a_name_are_one_wanted_page(self):
        make("A", "a", content="[[Lost Tower]] [[lost tower|there]]")
        make("B", "b", content="[[Lost Tower]] !page:the tower:lost-tower")
        make("C", "c", content="[[Baron]]")
        self.assertEqual(
            self.summary(),
            [("Lost Tower", "lost-tower", 2), ("Baron", "baron", 1)],
        )

    def test_the_former_syntax_alone_gives_its_label(self):
        make("A", "a", content="!page:The Keep:keep")
        self.assertEqual(self.summary(), [("The Keep", "keep", 1)])

    def test_sessions_and_calendar_entries_count(self):
        make("A", "a", content="[[Baron]]")
        session = self.session("[[Baron]] and [[A]]")
        entry = self.entry("[[baron]]")
        (baron,) = self.wanted()
        self.assertEqual(
            list(baron.sources),
            [
                (Page, Page.objects.get(slug="a").pk),
                (Session, session.pk),
                (CalendarEntry, entry.pk),
            ],
        )

    def test_gm_notes_and_code_do_not_count(self):
        text = ":::gm\n[[Traitor]]\n:::\n\n`[[In code]]`"
        make("A", "a", content=text)
        self.session(text)
        self.entry(text)
        self.assertEqual(self.wanted(), [])

    def test_the_texts_of_a_module_that_is_off_do_not_count(self):
        self.session("[[From a session]]")
        self.entry("[[From the calendar]]")
        self.switch(campaigns_enabled=False)
        self.assertEqual([w.slug for w in self.wanted()], ["from-the-calendar"])
        self.switch(campaigns_enabled=True, calendar_enabled=False)
        self.assertEqual([w.slug for w in self.wanted()], ["from-a-session"])

    def test_a_page_leaves_the_list_once_written(self):
        make("A", "a", content="[[Baron]]")
        self.session("[[Baron]]")
        make("Baron", "the-baron")
        self.assertEqual(self.wanted(), [])

    def test_a_record_that_is_out_of_date_is_ignored(self):
        source = make("A", "a")
        make("Baron", "baron")
        PageLink.objects.create(
            from_page=source, target_slug="baron", target_title="Baron", label="Baron"
        )
        PageLink.objects.create(from_page=source, target_slug="baron", label="him")
        self.assertEqual(self.wanted(), [])

    def test_names_in_other_scripts_stay_apart(self):
        make("A", "a", content="[[Башня]] [[башня]] [[Замок]]")
        self.assertEqual(sorted(self.summary()), [("Башня", "", 1), ("Замок", "", 1)])

    def test_a_named_folder_gives_the_parent(self):
        north = make("North", "north")
        make("A", "a", content="[[North/Lighthouse]] [[Nowhere/Inn]]")
        parents = {w.title: w.parent for w in self.wanted()}
        self.assertEqual(parents, {"Lighthouse": north.pk, "Inn": None})


class WantedPagesScreenTests(WorldTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("health-wanted-pages")
        self.north = make("North", "north")
        self.source = make("A", "a", content="[[North/Lighthouse]]")

    def login(self, *permissions, **fields):
        fields.setdefault("is_staff", True)
        user = User.objects.create_user("reader", password="x", **fields)
        user.user_permissions.set(Permission.objects.filter(codename__in=permissions))
        self.client.force_login(user)

    def test_the_list_and_its_links(self):
        self.login("change_page", "add_page")
        response = self.client.get(self.url)
        self.assertContains(response, "Lighthouse")
        self.assertContains(
            response, reverse("admin:pages_page_change", args=[self.source.pk])
        )
        self.assertContains(
            response,
            f"{reverse('admin:pages_page_add')}?title=Lighthouse&amp;slug=lighthouse"
            f"&amp;parent={self.north.pk}",
        )

    def test_without_the_right_to_add_there_is_no_button(self):
        self.login("change_page")
        response = self.client.get(self.url)
        self.assertContains(response, "Lighthouse")
        self.assertNotContains(response, "Create this page")

    def test_a_text_one_may_not_open_is_named_without_a_link(self):
        session = self.session("[[Baron]]", title="Secret meeting")
        self.login("change_page")
        response = self.client.get(self.url)
        self.assertContains(response, "Secret meeting")
        self.assertNotContains(
            response, reverse("admin:campaigns_session_change", args=[session.pk])
        )

    def test_the_form_is_filled_in(self):
        self.login("change_page", "add_page")
        response = self.client.get(
            reverse("admin:pages_page_add"),
            {"title": "Lighthouse", "slug": "lighthouse", "parent": self.north.pk},
        )
        initial = response.context["adminform"].form.initial
        self.assertEqual(initial["title"], "Lighthouse")
        self.assertEqual(initial["slug"], "lighthouse")
        self.assertEqual(str(initial["parent"]), str(self.north.pk))

    def test_staff_with_the_right_only(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.login()
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_a_player_is_sent_to_the_sign_in(self):
        self.login(is_staff=False)
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_the_module_can_be_turned_off(self):
        self.client.force_login(
            User.objects.create_superuser("root", "r@example.com", "x")
        )
        menu = reverse("admin:index")
        self.assertContains(self.client.get(menu), self.url)
        self.switch(health_enabled=False)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertNotContains(self.client.get(menu), self.url)

    def test_the_number_of_queries_does_not_grow_with_the_texts(self):
        self.login("change_page", "add_page")

        def count():
            self.client.get(self.url)  # builds the structure of the wiki
            with CaptureQueriesContext(connection) as queries:
                self.client.get(self.url)
            return len(queries)

        self.session("[[One]]")
        self.entry("[[Two]]")
        few = count()
        for i in range(5):
            make(f"P{i}", f"p{i}", content=f"[[Missing {i}]] [[North/Gone {i}]]")
            self.session(f"[[Missing {i}]]", title=f"S{i}")
            self.entry(f"[[Missing {i}]]", title=f"E{i}")
        self.assertEqual(count(), few)
