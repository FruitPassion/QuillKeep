import json

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from campaigns.models import Campaign, Session
from core.visibility import VIS_GROUPS, VIS_PRIVATE
from pages.models import Page, Tag
from setup.models import InstanceSettings
from setup.tests.utils import InstanceTestCase, make_settings
from timeline.models import (
    Calendar,
    CalendarEntry,
    CalendarInstant,
    CalendarMonth,
    CalendarSpan,
    Era,
    Season,
    SeasonSegment,
)
from timeline.utils import CalendarContext, entry_visible_for, visible_entries


class TimelineTestCase(InstanceTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        make_settings()
        self.calendar = Calendar.objects.create(name="Reckoning", slug="reckoning")
        for order, name in enumerate(("Frost", "Bloom", "Sun"), start=1):
            CalendarMonth.objects.create(
                calendar=self.calendar, order=order, name=name, length_days=30
            )

    def instant(self, year, month=1, day=1, **fields):
        return CalendarInstant.objects.get_or_create(
            calendar=self.calendar,
            year=year,
            month=self.calendar.months.get(order=month),
            day=day,
            defaults=fields,
        )[0]

    def entry(self, start, end=None, **fields):
        span = CalendarSpan.objects.create(
            calendar=self.calendar,
            start=self.instant(*start),
            end=self.instant(*end) if end else None,
        )
        return CalendarEntry.objects.create(calendar=self.calendar, span=span, **fields)

    def page(self, title, **fields):
        fields.setdefault("slug", title.lower().replace(" ", "-"))
        fields.setdefault("type", Page.TYPE_EVENT)
        return Page.objects.create(title=title, content_md="Text", **fields)

    def data(self, user=None):
        if user:
            self.client.force_login(user)
        response = self.client.get(reverse("calendar-timeline"))
        self.assertEqual(response.status_code, 200)
        return json.loads(json_of(response))

    def titles(self, user=None):
        return [row["title"] for row in self.data(user)["entries"]]


def json_of(response) -> str:
    """The data the page hands to the script, as the browser reads it."""
    import re

    html = response.content.decode()
    found = re.search(
        r'<script id="timeline-data" type="application/json">(.*?)</script>',
        html,
        re.S,
    )
    return found.group(1)


class PageTests(TimelineTestCase):
    def test_the_page_is_there_with_its_tabs(self):
        self.entry((1,), title="A")
        for url in ("calendar", "calendar-timeline", "calendar-overview"):
            html = self.client.get(reverse(url)).content.decode()
            self.assertIn(reverse("calendar-timeline"), html)

    def test_without_a_calendar_it_says_so(self):
        self.calendar.delete()
        response = self.client.get(reverse("calendar-timeline"))
        self.assertContains(response, "No calendar has been defined")

    def test_it_is_gone_with_the_module(self):
        row = InstanceSettings.objects.get(pk=1)
        row.calendar_enabled = False
        row.save()
        self.assertEqual(self.client.get("/calendar/timeline/").status_code, 404)

    def test_the_compact_timeline_is_gone_from_the_list(self):
        self.entry((1,), title="A")
        self.assertNotContains(self.client.get(reverse("calendar")), "Compact timeline")


class DataTests(TimelineTestCase):
    def test_the_calendar_and_the_eras_are_sent_as_numbers(self):
        Era.objects.create(
            calendar=self.calendar,
            name="First age",
            abbrev="FA",
            color="#b7791f",
            start=self.instant(1),
            end=self.instant(5, 3, 30),
        )
        Era.objects.create(
            calendar=self.calendar,
            name="Before",
            order=2,
            end=self.instant(0, 3, 30),
        )
        self.entry((2, 2, 3), title="A")
        data = self.data()
        self.assertEqual(data["calendar"]["year_length"], 90)
        self.assertEqual(
            [m["name"] for m in data["calendar"]["months"]], ["Frost", "Bloom", "Sun"]
        )
        first, before = data["eras"]
        self.assertEqual((first["start"], first["end"]), (90, 5 * 90 + 89))
        self.assertIsNone(before["start"])
        self.assertEqual(data["entries"][0]["start"], 2 * 90 + 30 + 2)

    def test_an_entry_is_named_like_in_the_list(self):
        page = self.page("The Fire")
        self.entry((1,), title="Own title", page=page)
        self.entry((2,), page=page)
        self.entry((3,), title="Only a title")
        rows = self.data()["entries"]
        self.assertEqual(
            [r["title"] for r in rows], ["Own title", "The Fire", "Only a title"]
        )
        self.assertEqual(rows[0]["url"], page.get_absolute_url())
        self.assertIsNone(rows[2]["url"])

    def test_the_date_is_written_with_its_era_and_vagueness(self):
        Era.objects.create(
            calendar=self.calendar, name="Age", abbrev="AG", start=self.instant(1)
        )
        self.entry((2, 2, 3), (4, 1, 1), title="Span")
        self.entry((5, 1, 1), title="Vague")
        self.instant(5, 1, 1).is_vague = True
        CalendarInstant.objects.filter(year=5).update(is_vague=True)
        rows = self.data()["entries"]
        self.assertEqual(rows[0]["when"], "3 Bloom 2 AG \u2192 1 Frost 4 AG")
        self.assertEqual(rows[1]["when"], "~1 Frost 5 AG")

    def test_a_character_with_an_end_is_a_life_and_anything_else_is_an_event(self):
        person = self.page("Mara", type=Page.TYPE_PERSON)
        event = self.page("The Fire")
        self.entry((1,), (60,), page=person)
        self.entry((70,), page=person)  # a character's event, not a life
        self.entry((1,), (2,), page=event)
        self.entry((3,), title="Title only")
        lanes = [r["lane"] for r in self.data()["entries"]]
        self.assertEqual(lanes, ["life", "event", "event", "event"])

    def test_a_session_is_on_its_own_line(self):
        campaign = Campaign.objects.create(title="Road", slug="road")
        session = Session.objects.create(campaign=campaign, title="Meeting")
        self.entry((1,), session=session)
        row = self.data()["entries"][0]
        self.assertEqual(row["lane"], "session")
        self.assertEqual(row["title"], "Meeting")
        self.assertEqual(row["campaign"], campaign.pk)
        self.assertEqual(row["url"], session.get_absolute_url())

    def test_filters_offer_only_what_is_used(self):
        tag = Tag.objects.create(name="War")
        Tag.objects.create(name="Unused")
        page = self.page("The Fire")
        page.tags.add(tag)
        self.page("Quiet", type=Page.TYPE_PLACE)
        self.entry((1,), page=page)
        self.entry((2,), title="No page")
        filters = self.data()["filters"]
        self.assertEqual(filters["types"], {"event": "Event"})
        self.assertEqual(filters["tags"], {str(tag.pk): "War"})
        self.assertEqual(filters["campaigns"], {})
        rows = self.data()["entries"]
        self.assertEqual((rows[0]["type"], rows[0]["tags"]), ("event", [tag.pk]))
        self.assertEqual((rows[1]["type"], rows[1]["tags"]), ("", []))

    def test_the_text_of_an_entry_does_not_leave(self):
        self.entry((1,), title="A", description_md="A secret to keep in the page")
        response = self.client.get(reverse("calendar-timeline"))
        self.assertNotContains(response, "A secret to keep")


class VisibilityTests(TimelineTestCase):
    def setUp(self):
        super().setUp()
        self.staff = User.objects.create_user(
            "staff", "s@example.com", "pw", is_staff=True
        )
        self.player = User.objects.create_user("player", "p@example.com", "pw")

    def test_a_private_page_is_for_the_staff_only(self):
        self.entry((1,), page=self.page("Hidden", visibility=VIS_PRIVATE))
        self.entry((2,), title="Open")
        self.assertEqual(self.titles(), ["Open"])
        self.client.logout()
        self.assertEqual(self.titles(self.player), ["Open"])
        self.client.logout()
        self.assertEqual(self.titles(self.staff), ["Hidden", "Open"])

    def test_a_page_that_is_not_published_is_not_shown(self):
        self.entry((1,), page=self.page("Draft", is_published=False))
        self.entry((2,), title="Open")
        self.assertEqual(self.titles(), ["Open"])
        self.client.logout()
        self.assertEqual(self.titles(self.staff), ["Open"])

    def test_the_session_of_a_campaign_one_may_not_read_is_not_shown(self):
        players = Group.objects.create(name="Players")
        self.player.groups.add(players)
        table = Campaign.objects.create(
            title="Table", slug="table", visibility=VIS_GROUPS
        )
        table.allowed_groups.add(players)
        secret = Campaign.objects.create(
            title="Below", slug="below", visibility=VIS_PRIVATE
        )
        open_ = Campaign.objects.create(title="Open", slug="open")
        for number, campaign in enumerate((table, secret, open_), start=1):
            session = Session.objects.create(
                campaign=campaign, title=f"S {campaign.title}"
            )
            self.entry((number,), session=session)
        self.assertEqual(self.titles(), ["S Open"])
        self.client.logout()
        self.assertEqual(self.titles(self.player), ["S Table", "S Open"])
        self.client.logout()
        self.assertEqual(self.titles(self.staff), ["S Table", "S Below", "S Open"])

    def test_the_filter_of_campaigns_lists_only_the_readable_ones(self):
        secret = Campaign.objects.create(
            title="Below", slug="below", visibility=VIS_PRIVATE
        )
        open_ = Campaign.objects.create(title="Open", slug="open")
        for number, campaign in enumerate((secret, open_), start=1):
            self.entry(
                (number,),
                session=Session.objects.create(campaign=campaign, title="S"),
            )
        self.assertEqual(self.data()["filters"]["campaigns"], {str(open_.pk): "Open"})

    def test_without_the_campaigns_module_no_session_shows(self):
        campaign = Campaign.objects.create(title="Road", slug="road")
        session = Session.objects.create(campaign=campaign, title="Meeting")
        self.entry((1,), session=session)  # named after its session: gone
        self.entry(
            (2,), session=session, title="Festival"
        )  # stays, without the session
        self.entry((3,), session=session, page=self.page("The Fire"))
        row = InstanceSettings.objects.get(pk=1)
        row.campaigns_enabled = False
        row.save()
        data = self.data()
        self.assertEqual(
            [r["title"] for r in data["entries"]], ["Festival", "The Fire"]
        )
        self.assertEqual({r["lane"] for r in data["entries"]}, {"event"})
        self.assertEqual({r["campaign"] for r in data["entries"]}, {None})
        self.assertEqual(data["filters"]["campaigns"], {})
        self.assertNotIn(
            "Meeting", self.client.get(reverse("calendar")).content.decode()
        )

    def test_the_fast_rule_agrees_with_the_rule_of_each_entry(self):
        players = Group.objects.create(name="Players")
        self.player.groups.add(players)
        campaign = Campaign.objects.create(
            title="Table", slug="table", visibility=VIS_GROUPS
        )
        campaign.allowed_groups.add(players)
        for number, user in enumerate((None, self.player, self.staff), start=1):
            page = self.page(
                f"P{number}", visibility=VIS_PRIVATE if number == 2 else "public"
            )
            self.entry((number,), page=page)
            self.entry(
                (number + 10,),
                session=Session.objects.create(campaign=campaign, title=f"S{number}"),
            )
        from django.contrib.auth.models import AnonymousUser
        from django.test import RequestFactory

        for user in (AnonymousUser(), self.player, self.staff):
            request = RequestFactory().get("/")
            request.user = user
            fast = {
                e.pk
                for e in visible_entries(
                    request, self.calendar, CalendarContext(self.calendar)
                )
            }
            slow = {
                e.pk
                for e in CalendarEntry.objects.all()
                if entry_visible_for(user, e)
                and not (e.page_id and not e.page.is_published)
            }
            self.assertEqual(fast, slow, user)


class ListTests(TimelineTestCase):
    def test_a_page_that_is_not_published_is_not_in_the_list(self):
        self.entry((1,), page=self.page("Draft", is_published=False))
        self.entry((2,), title="Open")
        html = self.client.get(reverse("calendar")).content.decode()
        self.assertNotIn("Draft", html)
        self.assertIn("Open", html)

    def test_the_list_does_not_cost_more_queries_with_more_entries(self):
        Era.objects.create(calendar=self.calendar, name="Age", start=self.instant(1))
        season = Season.objects.create(calendar=self.calendar, name="Cold")
        SeasonSegment.objects.create(
            season=season,
            start_month_order=1,
            start_day=1,
            end_month_order=2,
            end_day=5,
        )
        tag = Tag.objects.create(name="War")

        def add(count):
            for index in range(count):
                page = self.page(f"Page {self.calendar.entries.count()} {index}")
                page.tags.add(tag)
                self.entry((index + 1, 1, index % 30 + 1), page=page)

        def queries():
            with CaptureQueriesContext(connection) as captured:
                for name in ("calendar", "calendar-timeline"):
                    self.assertEqual(self.client.get(reverse(name)).status_code, 200)
            return len(captured)

        add(1)
        few = queries()
        add(15)
        self.assertEqual(queries(), few)


class EntryRuleTests(TimelineTestCase):
    def test_an_entry_may_be_linked_to_any_page(self):
        person = self.page("Mara", type=Page.TYPE_PERSON)
        entry = self.entry((1,), page=person)
        entry.full_clean()  # no longer limited to the pages of type Event


class ReachabilityTests(TimelineTestCase):
    def test_a_page_under_one_that_is_not_published_does_not_show_anywhere(self):
        draft = self.page("Draft", is_published=False)
        child = self.page("Child", parent=draft, slug="child")
        self.entry((1,), page=child)
        self.entry((2,), title="Open")
        staff = User.objects.create_user("st", "s@example.com", "pw", is_staff=True)
        for user in (None, staff):
            self.client.logout()
            self.assertEqual(self.titles(user), ["Open"])
            self.assertEqual(self.client.get(child.get_absolute_url()).status_code, 404)
            html = self.client.get(reverse("calendar")).content.decode()
            self.assertNotIn(">Child<", html)
            self.assertNotIn(child.get_absolute_url(), html)

    def test_a_published_page_in_a_published_branch_shows(self):
        parent = self.page("Parent")
        child = self.page("Child", parent=parent, slug="child")
        self.entry((1,), page=child)
        self.assertEqual(self.titles(), ["Child"])
        self.assertEqual(self.client.get(child.get_absolute_url()).status_code, 200)


class SafetyTests(TimelineTestCase):
    def test_only_a_plain_hexadecimal_colour_is_sent_for_an_era(self):
        for order, colour in enumerate(
            ("#b7791f", "#abc", "red;background:url(//x)", "javascript:1", ""), start=1
        ):
            Era.objects.create(
                calendar=self.calendar,
                name=f"Era {order}",
                order=order,
                color=colour,
                start=self.instant(order),
            )
        colours = [era["color"] for era in self.data()["eras"]]
        self.assertEqual(colours, ["#b7791f", "#abc", "", "", ""])

    def test_a_season_that_names_a_month_that_does_not_exist_is_no_error(self):
        season = Season.objects.create(calendar=self.calendar, name="Odd")
        SeasonSegment.objects.create(
            season=season,
            start_month_order=2,
            start_day=1,
            end_month_order=9,
            end_day=4,
        )
        self.entry((1, 3, 10), title="Late")
        for name in ("calendar", "calendar-timeline"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        context = CalendarContext(self.calendar)
        self.assertEqual(context.day_of_year(9, 4), 90 + 3)
        self.assertEqual(context.day_of_year(0, 1), 0)
        self.assertEqual(context.day_of_year(2, 5), 34)


class OtherPagesQueryTests(TimelineTestCase):
    def count(self, url):
        with CaptureQueriesContext(connection) as captured:
            self.assertEqual(self.client.get(url).status_code, 200)
        return len(captured)

    def test_a_page_and_a_session_do_not_cost_more_with_more_entries(self):
        Era.objects.create(calendar=self.calendar, name="Age", start=self.instant(1))
        page = self.page("The Fire")
        campaign = Campaign.objects.create(title="Road", slug="road")
        session = Session.objects.create(campaign=campaign, title="Meeting")
        urls = (page.get_absolute_url(), session.get_absolute_url())

        def add(count):
            for index in range(count):
                self.entry((index + 1, 1, index % 30 + 1), page=page, title=f"E{index}")
                self.entry((index + 1, 2, index % 30 + 1), session=session)

        def cost():
            for url in urls:  # a first visit fills the caches that a save empties
                self.client.get(url)
            return [self.count(url) for url in urls]

        add(1)
        few = cost()
        add(15)
        self.assertEqual(cost(), few)
