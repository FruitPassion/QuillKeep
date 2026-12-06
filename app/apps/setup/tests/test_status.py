from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import override_settings
from django.urls import reverse
from django.utils import translation

from pages import search
from pages.models import Page
from setup import status
from setup.tests.utils import InstanceTestCase, make_settings

User = get_user_model()
URL = "admin:setup_instancesettings_status"


class StatusTestCase(InstanceTestCase):
    def setUp(self):
        translation.activate("en")
        self.addCleanup(translation.deactivate)
        make_settings(site_name="Mon monde")
        self.admin = User.objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(self.admin)

    def page(self):
        return self.client.get(reverse(URL))


class AccessTests(StatusTestCase):
    def test_superuser_sees_it(self):
        response = self.page()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mon monde")
        self.assertContains(response, status.app_version())

    def test_it_needs_the_permission_of_the_settings(self):
        staff = User.objects.create_user("staff", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.page().status_code, 403)
        staff.user_permissions.add(
            Permission.objects.get(codename="change_instancesettings")
        )
        self.client.force_login(User.objects.get(pk=staff.pk))
        self.assertEqual(self.page().status_code, 200)

    def test_visitors_are_sent_to_sign_in(self):
        self.client.logout()
        self.assertEqual(self.page().status_code, 302)

    def test_menu_entry_follows_the_permission(self):
        self.assertContains(self.client.get(reverse("admin:index")), reverse(URL))
        staff = User.objects.create_user("staff", is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename="view_page"))
        self.client.force_login(User.objects.get(pk=staff.pk))
        self.assertNotContains(self.client.get(reverse("admin:index")), reverse(URL))


class ContentTests(StatusTestCase):
    def test_counts(self):
        for n in range(3):
            Page.objects.create(title=f"P{n}", slug=f"p{n}", content_md="x")
        sections = {s.title: s for s in status.collect(status_config())}
        rows = {r.label: r.value for r in sections["Database"].rows}
        self.assertEqual(rows["Pages"], "3")
        self.assertEqual(rows["Users"], "1")
        self.assertIn("Journal mode", rows)  # the test database lives in memory

    def test_integrity_check_only_on_request(self):
        self.assertNotContains(self.page(), "Integrity check")
        deep = self.client.get(
            reverse(URL), {"check": "1"}, headers={"accept-language": "en"}
        )
        self.assertContains(deep, "Integrity check")

    @override_settings(DEBUG=True)
    def test_debug_is_flagged(self):
        response = self.page()
        self.assertContains(response, "wf-status__alerts")
        self.assertContains(response, "<strong>DEBUG</strong>")

    def test_a_missing_page_in_the_index_is_flagged(self):
        lost = Page.objects.create(title="Lost", slug="lost", content_md="x")
        search.remove_page(lost.pk)
        self.assertContains(self.page(), "rebuild_index")

    def test_plain_http_on_a_public_wiki_is_flagged(self):
        with override_settings(SITE_URL="http://wiki.example.org"):
            self.assertContains(self.page(), "HTTPS")
        with override_settings(SITE_URL="https://wiki.example.org"):
            self.assertNotContains(self.page(), "should be served over HTTPS")

    @override_settings(INSTANCE_OVERRIDES={"site_name": "Forced"})
    def test_forced_settings_show_the_variable_not_the_value(self):
        html = self.page().content.decode()
        self.assertIn("SITE_NAME", html)

    def test_no_secret_value_ever_shows(self):
        make_settings(
            discord_client_id="client-id-123", discord_secret="very-secret-xyz"
        )
        with override_settings(
            SECRET_KEY="the-secret-key-" + "k" * 30,
            EMAIL_HOST_PASSWORD="smtp-password-abc",
        ):
            self.client.force_login(self.admin)  # the key signs the session
            html = self.page().content.decode()
        for secret in (
            "very-secret-xyz",
            "client-id-123",
            "the-secret-key-",
            "smtp-password-abc",
        ):
            self.assertNotIn(secret, html)
        self.assertIn("Discord", html)


class PerformanceTests(StatusTestCase):
    def rows(self, deep=False):
        translation.activate("en")  # a request leaves its own language active
        sections = {s.title: s for s in status.collect(status_config(), deep=deep)}
        return {r.label: r for r in sections["Performance"].rows}

    def test_the_section_is_there(self):
        self.assertContains(self.page(), "Performance")
        rows = self.rows()
        self.assertEqual(rows["Cache"].level, status.OK)
        self.assertIn(
            "database", rows["Cache"].value
        )  # tests run on the database cache
        self.assertIn("CACHE_URL", rows)  # and the page says how to do better

    def test_a_cache_that_does_not_answer_is_flagged(self):
        down = {
            "default": {
                "BACKEND": "core.cache.ResilientRedisCache",
                "LOCATION": "redis://127.0.0.1:1/0",
                "OPTIONS": {"socket_connect_timeout": 0.1, "socket_timeout": 0.1},
            }
        }
        with override_settings(CACHES=down):
            row = self.rows()["Cache"]
        self.assertEqual(row.level, status.WARN)
        self.assertIn("no answer", row.value)

    def test_the_cost_of_a_cold_start_is_measured_on_request_only(self):
        self.assertNotIn("Rebuilding the access map and the navigation", self.rows())
        row = self.rows(deep=True)["Rebuilding the access map and the navigation"]
        self.assertTrue(row.value.endswith(" ms"))

    @override_settings(PUBLIC_CACHE_SECONDS=0)
    def test_page_cache_off_is_said(self):
        self.assertEqual(
            self.rows()["Pages kept for visitors who are not signed in"].value,
            "not kept",
        )


def status_config():
    from setup.services import get_instance_settings

    return get_instance_settings()


class MenuHighlightTests(StatusTestCase):
    """Only the entry of the current page is highlighted (the two share a URL prefix)."""

    def active_links(self, url):
        html = self.client.get(url).content.decode()
        import re

        return {
            href
            for href in re.findall(
                r'<a[^>]*href="([^"]+)"[^>]*class="[^"]*\bfont-semibold\b', html
            )
        }

    def test_status_page_highlights_only_itself(self):
        status_url = reverse(URL)
        settings_url = reverse("admin:setup_instancesettings_changelist")
        active = self.active_links(status_url)
        self.assertIn(status_url, active)
        self.assertNotIn(settings_url, active)

    def test_settings_page_highlights_only_itself(self):
        settings_url = reverse("admin:setup_instancesettings_changelist")
        active = self.active_links(
            reverse("admin:setup_instancesettings_change", args=[1])
        )
        self.assertIn(settings_url, active)
        self.assertNotIn(reverse(URL), active)
