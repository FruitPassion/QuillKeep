import re
from pathlib import Path

import unfold
from django.conf import settings
from django.contrib import admin
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.test import RequestFactory, override_settings
from django.urls import reverse

from campaigns.models import Campaign, Session
from notifications.models import Notification
from pages.models import Page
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

User = get_user_model()

CAMPAIGN_ADMIN = ("campaigns_campaign", "campaigns_session")
CALENDAR_ADMIN = (
    "timeline_calendar",
    "timeline_calendarentry",
    "timeline_era",
    "timeline_season",
)


class ModuleTestCase(InstanceTestCase):
    """A small world that uses both modules."""

    def setUp(self):
        make_settings()
        self.page = Page.objects.create(
            title="The Great Fire", slug="fire", content_md="Text", type=Page.TYPE_EVENT
        )
        self.campaign = Campaign.objects.create(title="Hidden Road", slug="road")
        self.session = Session.objects.create(
            campaign=self.campaign, title="Secret meeting"
        )
        self.session.entities.add(self.page)
        self.calendar = Calendar.objects.create(name="Reckoning", slug="reckoning")
        self.month = CalendarMonth.objects.create(
            calendar=self.calendar, order=1, name="Firstmonth", length_days=30
        )

    def entry(self, day=1, **fields):
        start = CalendarInstant.objects.create(
            calendar=self.calendar, year=1, month=self.month, day=day
        )
        span = CalendarSpan.objects.create(calendar=self.calendar, start=start)
        return CalendarEntry.objects.create(calendar=self.calendar, span=span, **fields)

    def switch(self, **fields):
        # Saved, not updated in bulk: saving is what tells the cache of the configuration.
        row = InstanceSettings.objects.get(pk=1)
        for name, value in fields.items():
            setattr(row, name, value)
        row.save()

    def login_admin(self):
        self.client.force_login(
            User.objects.create_superuser("root", "r@example.com", "pw")
        )

    def campaign_urls(self):
        return (
            "/campaigns/",
            "/campaigns/road/",
            f"/campaigns/road/session/{self.session.pk}/",
        )

    calendar_urls = ("/calendar/", "/calendar/overview/", "/calendar/timeline/")


class ModuleSettingTests(ModuleTestCase):
    def test_both_are_on_by_default(self):
        config = get_instance_settings()
        self.assertTrue(config.campaigns_enabled and config.calendar_enabled)

    @override_settings(
        INSTANCE_OVERRIDES={"campaigns_enabled": False, "calendar_enabled": True}
    )
    def test_the_environment_wins(self):
        self.switch(campaigns_enabled=True, calendar_enabled=False)
        config = get_instance_settings()
        self.assertFalse(config.campaigns_enabled)
        self.assertTrue(config.calendar_enabled)
        self.assertEqual(config.locked["campaigns_enabled"], "ENABLE_CAMPAIGNS")

    def test_editable_in_the_instance_settings(self):
        self.login_admin()
        url = reverse("admin:setup_instancesettings_change", args=[1])
        self.assertContains(self.client.get(url), 'name="campaigns_enabled"')
        self.client.post(
            url,
            {
                "default_language": "en",
                "theme": "classic",
                "background_veil": "medium",
                "banner_fit": "cover",
                "banner_position": "center",
                "primary_color": "#2563eb",
                "registration_mode": "closed",
                "calendar_enabled": "on",
            },
        )
        row = InstanceSettings.load()
        self.assertEqual((row.campaigns_enabled, row.calendar_enabled), (False, True))


class AdminSearchTests(ModuleTestCase):
    """The command palette (Ctrl+K) of the admin."""

    def search(self, term):
        return self.client.get(reverse("admin:search"), {"s": term}).content.decode()

    def test_a_module_that_is_off_leaves_the_results_at_once(self):
        self.login_admin()
        self.assertIn("Hidden Road", self.search("hidden"))  # now cached
        response = self.client.post(
            reverse("admin:setup_instancesettings_change", args=[1]),
            {
                "default_language": "en",
                "theme": "classic",
                "background_veil": "medium",
                "banner_fit": "cover",
                "banner_position": "center",
                "primary_color": "#2563eb",
                "registration_mode": "closed",
                "calendar_enabled": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("Hidden Road", self.search("hidden"))


class PublicPagesTests(ModuleTestCase):
    def assert_statuses(self, urls, status):
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, status, url)

    def test_everything_is_there_when_enabled(self):
        self.entry(page=self.page)
        self.assert_statuses(self.campaign_urls() + self.calendar_urls, 200)
        html = self.client.get("/fire/").content.decode()
        for expected in ("/campaigns/", "/calendar/", "Secret meeting"):
            self.assertIn(expected, html)
        self.assertIn("Reckoning", html)

    def test_campaigns_off(self):
        self.entry(page=self.page)
        self.switch(campaigns_enabled=False)
        self.assert_statuses(self.campaign_urls(), 404)
        self.assert_statuses(self.calendar_urls, 200)
        html = self.client.get("/fire/").content.decode()
        self.assertNotIn("/campaigns/", html)
        self.assertNotIn("Secret meeting", html)
        self.assertIn("Reckoning", html)  # the calendar stays

    def test_calendar_off(self):
        self.entry(page=self.page)
        self.switch(calendar_enabled=False)
        self.assert_statuses(self.calendar_urls, 404)
        self.assert_statuses(self.campaign_urls(), 200)
        html = self.client.get("/fire/").content.decode()
        self.assertNotIn("/calendar/", html)
        self.assertNotIn("Reckoning", html)
        self.assertIn("Secret meeting", html)

    def test_session_page_drops_its_calendar_section_when_the_calendar_is_off(self):
        self.entry(session=self.session)
        url = self.campaign_urls()[2]
        self.assertContains(self.client.get(url), "Reckoning")
        self.switch(calendar_enabled=False)
        self.assertNotContains(self.client.get(url), "Reckoning")

    def test_turning_a_module_back_on_restores_everything(self):
        self.switch(campaigns_enabled=False, calendar_enabled=False)
        self.switch(campaigns_enabled=True, calendar_enabled=True)
        self.assert_statuses(self.campaign_urls() + self.calendar_urls, 200)
        self.assertEqual(Session.objects.count(), 1)


class CalendarWithoutCampaignsTests(ModuleTestCase):
    def calendar_html(self):
        return self.client.get("/calendar/").content.decode()

    def test_an_entry_with_its_own_title_stays_without_any_trace_of_the_session(self):
        entry = self.entry(session=self.session, title="Festival")
        self.assertIn("Hidden Road", self.calendar_html())
        self.switch(campaigns_enabled=False)
        html = self.calendar_html()
        self.assertIn("Festival", html)
        for hidden in ("Secret meeting", "Hidden Road", "/campaigns/"):
            self.assertNotIn(hidden, html)
        entry.refresh_from_db()
        self.assertEqual(entry.session, self.session)  # nothing was saved

    def test_an_entry_that_is_only_a_session_disappears(self):
        self.entry(session=self.session)
        self.assertIn("Secret meeting", self.calendar_html())
        self.switch(campaigns_enabled=False)
        self.assertNotIn("Secret meeting", self.calendar_html())

    def test_a_private_campaign_stays_private(self):
        self.campaign.visibility = "private"
        self.campaign.save()
        self.entry(session=self.session, title="Festival")
        self.switch(campaigns_enabled=False)
        self.assertNotIn("Festival", self.calendar_html())

    def test_the_admin_hides_the_session_and_keeps_it(self):
        entry = self.entry(session=self.session, title="Festival")
        self.login_admin()
        url = reverse("admin:timeline_calendarentry_change", args=[entry.pk])
        self.assertContains(self.client.get(url), 'name="session"')
        self.switch(campaigns_enabled=False)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'name="session"')
        changelist = reverse("admin:timeline_calendarentry_changelist")
        self.assertEqual(self.client.get(changelist + "?q=Fest").status_code, 200)
        response = self.client.post(
            url,
            {
                "calendar": self.calendar.pk,
                "title": "Renamed",
                "description_md": "",
                "page": "",
                "start_year": 1,
                "start_month": self.month.pk,
                "start_day": 2,
                "end_year": "",
                "end_month": "",
                "end_day": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        entry.refresh_from_db()
        self.assertEqual((entry.title, entry.session), ("Renamed", self.session))


class AdminTests(ModuleTestCase):
    def setUp(self):
        super().setUp()
        self.login_admin()

    def menu(self):
        response = self.client.get(reverse("admin:index"))
        groups = response.context["sidebar_navigation"]
        links = [
            str(item["link"])
            for group in groups
            for item in group["items"]
            if item["has_permission"]
        ]
        return [str(group["title"]) for group in groups], links

    def assert_models(self, names, status):
        for name in names:
            for view in ("changelist", "add"):
                url = reverse(f"admin:{name}_{view}")
                response = self.client.get(url)
                if status == 200 and view == "add" and name == "timeline_calendar":
                    # Refused by the model admin itself: one calendar only, and it exists.
                    self.assertEqual(response.status_code, 403, url)
                else:
                    self.assertEqual(response.status_code, status, url)

    def test_all_there_when_enabled(self):
        titles, links = self.menu()
        self.assertTrue(any("/campaigns/" in link for link in links))
        self.assertTrue(any("/timeline/" in link for link in links))
        self.assert_models(CAMPAIGN_ADMIN + CALENDAR_ADMIN, 200)

    def test_campaigns_off(self):
        before, _links = self.menu()
        self.switch(campaigns_enabled=False)
        titles, links = self.menu()
        self.assertEqual(len(titles), len(before) - 1)  # no empty group title left
        self.assertFalse(any("/campaigns/" in link for link in links))
        self.assert_models(CAMPAIGN_ADMIN, 403)
        self.assert_models(("timeline_calendarentry",), 200)
        self.assertNotContains(
            self.client.get(reverse("admin:index")), "/admin/campaigns/"
        )

    def test_calendar_off(self):
        before, _links = self.menu()
        self.switch(calendar_enabled=False)
        titles, links = self.menu()
        self.assertEqual(len(titles), len(before) - 1)
        self.assertFalse(any("/timeline/" in link for link in links))
        self.assert_models(CALENDAR_ADMIN, 403)
        self.assert_models(CAMPAIGN_ADMIN, 200)
        self.assertNotContains(
            self.client.get(reverse("admin:index")), "/admin/timeline/"
        )


class RecentActionsTests(ModuleTestCase):
    """The "Recent actions" panel of the admin home page."""

    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(self.admin)

    def log(self, obj, name):
        LogEntry.objects.create(
            user=self.admin,
            content_type=ContentType.objects.get_for_model(obj),
            object_id=str(obj.pk),
            object_repr=name,
            action_flag=CHANGE,
        )

    def panel(self):
        html = self.client.get(reverse("admin:index")).content.decode()
        start = html.find('id="recent-actions-module"')
        return "" if start < 0 else html[start:]

    def test_entries_of_a_module_that_is_off_are_left_out(self):
        self.log(self.page, "LOG-PAGE")
        self.log(self.campaign, "LOG-CAMPAIGN")
        self.log(self.calendar, "LOG-CALENDAR")
        everything = self.panel()
        for name in ("LOG-PAGE", "LOG-CAMPAIGN", "LOG-CALENDAR"):
            self.assertIn(name, everything)

        self.switch(campaigns_enabled=False)
        panel = self.panel()
        self.assertNotIn("LOG-CAMPAIGN", panel)
        self.assertIn("LOG-CALENDAR", panel)
        self.assertIn("LOG-PAGE", panel)

        self.switch(campaigns_enabled=True, calendar_enabled=False)
        panel = self.panel()
        self.assertIn("LOG-CAMPAIGN", panel)
        self.assertNotIn("LOG-CALENDAR", panel)

    def test_the_panel_disappears_when_nothing_is_left(self):
        self.log(self.campaign, "LOG-CAMPAIGN")
        self.switch(campaigns_enabled=False)
        self.assertEqual(self.panel(), "")

    def test_older_visible_entries_still_show_behind_many_hidden_ones(self):
        self.log(self.page, "LOG-PAGE")
        for number in range(30):
            self.log(self.campaign, f"LOG-CAMPAIGN-{number}")
        self.switch(campaigns_enabled=False)
        self.assertIn("LOG-PAGE", self.panel())

    def test_our_copy_of_the_unfold_template_follows_the_original(self):
        # templates/unfold/helpers/history.html is a copy with three changes. If this fails after
        # an upgrade of django-unfold, copy the new original again and reapply them.
        original = (
            Path(unfold.__file__).parent / "templates/unfold/helpers/history.html"
        ).read_text()
        ours = (
            settings.BASE_DIR.parent / "templates/unfold/helpers/history.html"
        ).read_text()
        ours = re.sub(r"\{% comment %\}.*?\{% endcomment %\}\n", "", ours, flags=re.S)
        ours = ours.replace(" module_filters %}", " %}")
        ours = ours.replace(
            "{% get_admin_log 100 as entries for_user user %}\n"
            '{% with admin_log=entries|of_enabled_modules:request|slice:":20" %}',
            "{% get_admin_log 20 as admin_log for_user user %}",
        )
        ours = ours.replace("{% endwith %}\n", "")
        self.assertEqual(ours.strip(), original.strip())


class PermissionPickerTests(ModuleTestCase):
    """Permissions of turned-off modules in the user and group forms."""

    def setUp(self):
        super().setUp()
        self.login_admin()
        self.campaign_perm = self.permission("campaigns", "change_campaign")
        self.calendar_perm = self.permission("timeline", "change_era")
        self.page_perm = self.permission("pages", "change_page")
        self.other_perm = self.permission("pages", "view_page")

    @staticmethod
    def permission(app, codename):
        return Permission.objects.get(content_type__app_label=app, codename=codename)

    def offered(self, url, field):
        form = self.client.get(url).context["adminform"].form
        return set(
            form.fields[field].queryset.values_list(
                "content_type__app_label", flat=True
            )
        )

    def post_user(self, user, permissions):
        url = reverse("admin:auth_user_change", args=[user.pk])
        inlines = {}
        for inline in ("alloweddiscorduser", "profile"):
            inlines |= {
                f"{inline}-TOTAL_FORMS": "0",
                f"{inline}-INITIAL_FORMS": "0",
                f"{inline}-MIN_NUM_FORMS": "0",
                f"{inline}-MAX_NUM_FORMS": "1",
            }
        return self.client.post(
            url,
            {
                "username": user.username,
                "date_joined_0": "2026-01-01",
                "date_joined_1": "00:00:00",
                "is_active": "on",
                "user_permissions": [p.pk for p in permissions],
                **inlines,
            },
        )

    def post_group(self, group, permissions):
        url = reverse("admin:auth_group_change", args=[group.pk])
        return self.client.post(
            url, {"name": group.name, "permissions": [p.pk for p in permissions]}
        )

    def subjects(self):
        user = User.objects.create_user("player", "p@example.org", "pw")
        group = Group.objects.create(name="Players")
        return (
            (
                "user_permissions",
                reverse("admin:auth_user_change", args=[user.pk]),
                user.user_permissions,
                lambda perms: self.post_user(user, perms),
            ),
            (
                "permissions",
                reverse("admin:auth_group_change", args=[group.pk]),
                group.permissions,
                lambda perms: self.post_group(group, perms),
            ),
        )

    def test_only_the_enabled_modules_are_offered(self):
        for field, url, _granted, _post in self.subjects():
            self.assertLessEqual({"campaigns", "timeline"}, self.offered(url, field))
            self.switch(campaigns_enabled=False)
            apps_offered = self.offered(url, field)
            self.assertNotIn("campaigns", apps_offered)
            self.assertIn("timeline", apps_offered)
            self.switch(campaigns_enabled=True, calendar_enabled=False)
            apps_offered = self.offered(url, field)
            self.assertIn("campaigns", apps_offered)
            self.assertNotIn("timeline", apps_offered)
            self.switch(calendar_enabled=True)

    def test_saving_keeps_the_hidden_permissions_already_granted(self):
        for field, url, granted, post in self.subjects():
            granted.set([self.campaign_perm, self.calendar_perm, self.page_perm])
            self.switch(campaigns_enabled=False, calendar_enabled=False)
            # The visible selection changes: one removed, one added.
            self.assertEqual(post([self.other_perm]).status_code, 302, field)
            self.assertEqual(
                set(granted.all()),
                {self.campaign_perm, self.calendar_perm, self.other_perm},
                field,
            )
            self.switch(campaigns_enabled=True, calendar_enabled=True)
            form = self.client.get(url).context["adminform"].form
            self.assertIn(self.campaign_perm.pk, [p.pk for p in form.initial[field]])

    def test_hidden_permissions_can_be_removed_again_once_the_module_is_on(self):
        for field, _url, granted, post in self.subjects():
            granted.set([self.campaign_perm])
            self.assertEqual(post([]).status_code, 302, field)
            self.assertEqual(list(granted.all()), [], field)


class CalendarEntryNameTests(ModuleTestCase):
    def test_a_session_only_entry_is_not_named_after_the_session(self):
        entry = self.entry(session=self.session)
        self.login_admin()
        urls = [
            reverse("admin:timeline_calendarentry_changelist"),
            reverse("admin:timeline_calendarentry_change", args=[entry.pk]),
            reverse("admin:timeline_calendarentry_delete", args=[entry.pk]),
        ]
        for url in urls:
            self.assertContains(self.client.get(url), "Secret meeting")
        self.switch(campaigns_enabled=False)
        for url in urls:
            self.assertNotContains(self.client.get(url), "Secret meeting")
        response = self.client.post(
            urls[0], {"action": "delete_selected", "_selected_action": [entry.pk]}
        )
        self.assertNotContains(response, "Secret meeting")


class CalendarCreationTests(ModuleTestCase):
    """One calendar per instance, created only by someone who may add calendars."""

    def can_add(self, user):
        request = RequestFactory().get("/")
        request.user = user
        return admin.site._registry[Calendar].has_add_permission(request)

    def staff(self, *codenames):
        user = User.objects.create_user(f"staff-{'-'.join(codenames)}", is_staff=True)
        user.user_permissions.set(Permission.objects.filter(codename__in=codenames))
        return User.objects.get(pk=user.pk)  # drop the permission cache

    def test_the_permission_is_required(self):
        self.calendar.delete()
        self.assertFalse(self.can_add(self.staff("view_calendar")))
        self.assertTrue(self.can_add(self.staff("add_calendar")))

    def test_a_second_calendar_is_refused(self):
        self.assertFalse(self.can_add(self.staff("add_calendar")))

    def test_not_while_the_module_is_off(self):
        self.calendar.delete()
        self.switch(calendar_enabled=False)
        self.assertFalse(self.can_add(self.staff("add_calendar")))


class NotificationTests(ModuleTestCase):
    """A notification that leads to a module that is off would only lead to a 404."""

    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("gm", "g@example.org", "pw", is_staff=True)
        self.client.force_login(self.user)
        for message, url in (
            # Stored with the language they had when they were made (or without it).
            ("About a session", "/fr/campaigns/road/session/1/"),
            ("About the calendar", "/en/calendar/"),
            ("About a page", "/fire/"),
            ("About a page called calendar-ish", "/fr/calendarium/"),
            ("Without a link", ""),
        ):
            Notification.objects.create(user=self.user, message=message, url=url)

    def shown(self):
        html = self.client.get(reverse("my-notifications")).content.decode()
        return [
            m
            for m in Notification.objects.values_list("message", flat=True)
            if m in html
        ]

    def test_everything_is_shown_while_both_modules_are_on(self):
        self.assertEqual(len(self.shown()), 5)

    def test_campaigns_off(self):
        self.switch(campaigns_enabled=False)
        shown = self.shown()
        self.assertNotIn("About a session", shown)
        self.assertEqual(len(shown), 4)

    def test_both_off_leaves_the_others(self):
        self.switch(campaigns_enabled=False, calendar_enabled=False)
        self.assertCountEqual(
            self.shown(),
            ["About a page", "About a page called calendar-ish", "Without a link"],
        )

    def test_the_unread_counter_follows(self):
        self.switch(campaigns_enabled=False, calendar_enabled=False)
        html = self.client.get("/fire/").content.decode()
        self.assertIn(">3</span>", html)


class ExchangeModuleTests(ModuleTestCase):
    """Import and export: a screen of the admin, with its entry in the menu."""

    def setUp(self):
        super().setUp()
        self.login_admin()
        self.url = reverse("exchange-import")

    def menu_links(self):
        groups = self.client.get(reverse("admin:index")).context["sidebar_navigation"]
        return [
            str(item["link"])
            for group in groups
            for item in group["items"]
            if item["has_permission"]
        ]

    def test_on_by_default(self):
        self.assertTrue(get_instance_settings().exchange_enabled)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertIn(self.url, self.menu_links())

    def test_off_it_is_gone_from_the_menu_and_answers_404(self):
        self.switch(exchange_enabled=False)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url).status_code, 404)
        self.assertNotIn(self.url, self.menu_links())
        # The other modules and the pages are untouched.
        self.assertEqual(self.client.get("/fire/").status_code, 200)
        self.assertEqual(self.client.get("/campaigns/").status_code, 200)

    def test_back_on_it_returns(self):
        self.switch(exchange_enabled=False)
        self.switch(exchange_enabled=True)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    @override_settings(INSTANCE_OVERRIDES={"exchange_enabled": False})
    def test_the_environment_wins(self):
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(
            get_instance_settings().locked["exchange_enabled"], "ENABLE_EXCHANGE"
        )
