import re
import tempfile
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core.utils.markdown import render_markdown
from maps.admin import MapAdmin
from maps.models import Map, MapMarker
from notifications.models import Notification
from notifications.queries import notifications_of, unread_count
from notifications.utils import log_change
from pages.models import Page
from setup.models import InstanceSettings
from setup.modules import hidden_url_pattern
from setup.services import get_instance_settings
from setup.tests.utils import InstanceTestCase, make_settings

User = get_user_model()

MAP_URLS = (
    "/maps/",
    "/maps/veyra/",
    "/maps/veyra/config.json",
    "/maps/veyra/markers.geojson",
)
TEXT = "Look at the island of Veyra below, drawn by the cartographers.\n\n!map:veyra\n"


class MapsModuleTestCase(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.map = Map.objects.create(
            title="Veyra", slug="veyra", image="maps/v.png", width_px=10, height_px=10
        )
        self.marker = MapMarker.objects.create(
            map=self.map, title="Port", x=1, y=1, description="A port."
        )

    def switch(self, **fields):
        # Saved, not updated in bulk: saving is what tells the cache of the configuration.
        row = InstanceSettings.objects.get(pk=1)
        for name, value in fields.items():
            setattr(row, name, value)
        row.save()

    def login_admin(self):
        user = User.objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(user)
        return user


class SettingTests(MapsModuleTestCase):
    def test_on_by_default(self):
        self.assertTrue(get_instance_settings().maps_enabled)

    @override_settings(INSTANCE_OVERRIDES={"maps_enabled": False})
    def test_the_environment_wins(self):
        self.switch(maps_enabled=True)
        config = get_instance_settings()
        self.assertFalse(config.maps_enabled)
        self.assertEqual(config.locked["maps_enabled"], "ENABLE_MAPS")

    def test_the_status_page_lists_the_module(self):
        from setup import status

        def modules():
            sections = status.collect(get_instance_settings())
            rows = {r.label: r.value for s in sections for r in s.rows}
            return rows["Modules"]

        self.assertIn("Maps", modules())
        self.switch(maps_enabled=False)
        self.assertNotIn("Maps", modules())


class PublicTests(MapsModuleTestCase):
    def test_the_endpoints_answer_when_on(self):
        for url in MAP_URLS:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_the_endpoints_are_gone_when_off_and_back_when_on_again(self):
        self.switch(maps_enabled=False)
        for url in MAP_URLS:
            self.assertEqual(self.client.get(url).status_code, 404, url)
        self.switch(maps_enabled=True)
        for url in MAP_URLS:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertEqual(MapMarker.objects.count(), 1)  # nothing was deleted


class ShortcodeTests(MapsModuleTestCase):
    def test_the_map_is_embedded_when_on(self):
        html = render_markdown(TEXT)
        self.assertIn('data-map="veyra"', html)

    def test_a_map_that_does_not_exist_is_missing_either_way(self):
        self.assertIn("Map not found: nowhere", render_markdown("!map:nowhere"))

    def test_off_it_is_not_found_and_not_embedded_without_reading_the_table(self):
        self.switch(maps_enabled=False)
        with CaptureQueriesContext(connection) as queries:
            html = render_markdown(TEXT)
        self.assertIn("Map not found: veyra", html)
        self.assertNotIn("map-embed", html)
        self.assertFalse([q for q in queries if "maps_map" in q["sql"]])

    def test_the_cached_html_follows_the_setting(self):
        cache.clear()
        self.assertIn("map-embed", render_markdown(TEXT))  # now cached
        self.switch(maps_enabled=False)
        self.assertNotIn("map-embed", render_markdown(TEXT))
        self.switch(maps_enabled=True)
        self.assertIn("map-embed", render_markdown(TEXT))

    def test_a_page_does_not_load_leaflet_markup_when_off(self):
        Page.objects.create(title="Isle", slug="isle", content_md=TEXT)
        self.assertContains(self.client.get("/isle/"), "map-embed")
        self.switch(maps_enabled=False)
        self.assertNotContains(self.client.get("/isle/"), "map-embed")


class AdminTests(MapsModuleTestCase):
    NAMES = ("maps_map", "maps_mapmarkericon")

    def setUp(self):
        super().setUp()
        self.login_admin()

    def statuses(self):
        return {
            name: self.client.get(reverse(f"admin:{name}_changelist")).status_code
            for name in self.NAMES
        }

    def test_the_models_leave_the_admin_and_come_back(self):
        self.assertEqual(set(self.statuses().values()), {200})
        self.switch(maps_enabled=False)
        self.assertEqual(set(self.statuses().values()), {403})
        self.assertNotContains(self.client.get(reverse("admin:index")), "/admin/maps/")
        self.switch(maps_enabled=True)
        self.assertEqual(set(self.statuses().values()), {200})

    def test_the_editor_offers_no_map_when_off(self):
        url = reverse("easymde-targets")
        self.assertEqual(len(self.client.get(url).json()["maps"]), 1)
        self.switch(maps_enabled=False)
        self.assertEqual(self.client.get(url).json()["maps"], [])


class NotificationTests(MapsModuleTestCase):
    def setUp(self):
        super().setUp()
        self.staff = self.login_admin()

    def notify(self):
        from django.contrib import admin

        model_admin = admin.site._registry[Map]
        assert isinstance(model_admin, MapAdmin)
        url = model_admin.log_url(self.map)
        log_change(self.staff, self.map, "update", "Map changed", url)
        return url

    def test_a_map_notification_leads_to_its_admin_page(self):
        url = self.notify()
        self.assertEqual(url, reverse("admin:maps_map_change", args=[self.map.pk]))
        self.assertEqual(Notification.objects.get().url, url)

    def test_a_deleted_object_leads_to_the_list(self):
        from django.contrib import admin

        model_admin = admin.site._registry[Map]
        self.assertEqual(
            model_admin.log_url(self.map, deleted=True),
            reverse("admin:maps_map_changelist"),
        )

    def test_the_notification_is_hidden_while_the_module_is_off(self):
        self.notify()

        def seen():
            request = RequestFactory().get(
                "/"
            )  # one per look: it keeps the settings it read
            return (
                notifications_of(self.staff, request).count(),
                unread_count(self.staff, request),
            )

        self.assertEqual(seen(), (1, 1))
        self.switch(maps_enabled=False)
        self.assertEqual(seen(), (0, 0))
        self.switch(maps_enabled=True)
        self.assertEqual(seen(), (1, 1))

    def test_the_pattern_keeps_matching_the_public_pages_of_the_other_modules(self):
        self.switch(maps_enabled=False, campaigns_enabled=False)
        pattern = re.compile(hidden_url_pattern())
        for url in (
            "/maps/veyra/config.json",
            "/fr/campaigns/road/",
            "/admin/maps/map/1/change/",
        ):
            self.assertTrue(pattern.search(url), url)
        for url in ("/calendar/", "/admin/pages/page/1/change/", "/veyra/"):
            self.assertFalse(pattern.search(url), url)


class SeedDemoTests(MapsModuleTestCase):
    def test_no_map_is_created_while_the_module_is_off(self):
        Map.objects.all().delete()
        self.switch(maps_enabled=False)
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        with override_settings(MEDIA_ROOT=media.name):
            call_command("seed_demo", stdout=StringIO())
        self.assertFalse(Map.objects.exists())
        self.assertFalse(Page.objects.filter(content_md__contains="!map:").exists())
