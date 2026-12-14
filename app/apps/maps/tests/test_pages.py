"""The list of the maps, the page of a map, "On the map" below a page, and the thumbnails."""

import importlib
import tempfile
from io import BytesIO

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from PIL import Image

from maps.models import Map, MapMarker
from pages.models import VIS_PRIVATE, Page
from setup.tests.utils import InstanceTestCase, make_settings

User = get_user_model()


def png(width=1200, height=600, name="v.png"):
    output = BytesIO()
    Image.new("RGB", (width, height), "teal").save(output, format="PNG")
    return SimpleUploadedFile(name, output.getvalue(), content_type="image/png")


class MapsTestCase(InstanceTestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        override = override_settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)
        make_settings()

    def make_map(self, title="Veyra", **fields):
        fields.setdefault("image", png())
        return Map.objects.create(title=title, width_px=1200, height_px=600, **fields)

    def marker(self, map_, page=None, title="Port", **fields):
        fields.setdefault("x", 10.5)
        return MapMarker.objects.create(
            map=map_, page=page, title=title, y=20, **fields
        )

    def page(self, title="Isle", **fields):
        fields.setdefault("content_md", "An island.")
        return Page.objects.create(title=title, slug=title.lower(), **fields)

    def login_staff(self):
        self.client.force_login(User.objects.create_superuser("gm", "g@e.com", "pw"))


class ListTests(MapsTestCase):
    def test_the_published_maps_by_title_with_their_thumbnail(self):
        veyra = self.make_map("Veyra")
        self.make_map("atlas")
        self.make_map("Secret", is_published=False)
        response = self.client.get("/maps/")
        self.assertEqual(
            [m.title for m in response.context["maps"]], ["atlas", "Veyra"]
        )
        self.assertContains(response, veyra.thumbnail.url)
        self.assertContains(response, 'href="/maps/veyra/"')
        self.assertNotContains(response, "Secret")

    def test_without_any_map(self):
        self.assertContains(self.client.get("/maps/"), "No map yet.")

    def test_a_map_whose_image_is_gone_has_an_icon(self):
        with self.assertLogs("maps.thumbnails", "INFO"):
            self.make_map(image="maps/gone.png")
        self.assertContains(self.client.get("/maps/"), "map-card__placeholder")

    def test_the_header_leads_to_the_list(self):
        self.assertContains(self.client.get("/maps/"), 'data-nav="maps"')


class DetailTests(MapsTestCase):
    def setUp(self):
        super().setUp()
        self.map = self.make_map()

    def get(self, query=""):
        return self.client.get(f"/maps/veyra/{query}")

    def test_the_map_is_on_its_page(self):
        response = self.get()
        self.assertContains(response, 'data-map="veyra"')
        self.assertNotContains(response, "data-marker")

    def test_an_unpublished_or_unknown_map_is_not_found(self):
        self.make_map("Secret", is_published=False)
        self.assertEqual(self.client.get("/maps/secret/").status_code, 404)
        self.assertEqual(self.client.get("/maps/nowhere/").status_code, 404)

    def test_the_marker_of_the_address_is_centred_on(self):
        port = self.marker(self.map)
        response = self.get(f"?marker={port.pk}")
        self.assertContains(response, f'data-marker="{port.pk}"')
        self.assertContains(response, 'data-center-x="10.5"')
        self.assertContains(response, 'data-zoom="1"')

    def test_a_marker_that_cannot_be_shown_is_ignored(self):
        elsewhere = self.marker(self.make_map("Atlas"))
        secret = self.marker(self.map, self.page(visibility=VIS_PRIVATE))
        for asked in (elsewhere.pk, secret.pk, "nope", "-1", "²", "9" * 30):
            response = self.get(f"?marker={asked}")
            self.assertEqual(response.status_code, 200, asked)
            self.assertNotContains(response, "data-marker")


class VisibilityTests(MapsTestCase):
    def setUp(self):
        super().setUp()
        self.map = self.make_map()

    def titles(self):
        response = self.client.get("/maps/veyra/markers.geojson")
        return sorted(f["properties"]["title"] for f in response.json()["features"])

    def test_a_marker_does_not_tell_of_a_page_the_reader_cannot_read(self):
        self.marker(self.map, self.page("Open"), title="Open")
        self.marker(self.map, self.page("Hidden", visibility=VIS_PRIVATE), "Hidden")
        self.marker(self.map, title="Bare")
        self.marker(self.map, title="Web", url="https://example.org/")
        self.assertEqual(self.titles(), ["Bare", "Open", "Web"])
        self.login_staff()
        self.assertEqual(self.titles(), ["Bare", "Hidden", "Open", "Web"])

    def test_a_page_whose_address_does_not_answer_has_no_marker(self):
        draft = self.page("Draft", is_published=False)
        below = self.page("Below", parent=draft)
        self.marker(self.map, draft, "Draft")
        self.marker(self.map, below, "Below")
        self.assertEqual(self.titles(), [])
        self.login_staff()
        self.assertEqual(self.titles(), [])

    def test_each_feature_names_its_marker(self):
        port = self.marker(self.map)
        response = self.client.get("/maps/veyra/markers.geojson")
        self.assertEqual(response.json()["features"][0]["properties"]["id"], port.pk)

    def test_the_queries_do_not_grow_with_the_markers(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.titles()
            return len(queries)

        self.marker(self.map, self.page("One"))
        count()  # settings and access sets, then kept
        few = count()
        for number in range(5):
            self.marker(self.map, self.page(f"Page{number}"))
        count()  # the new pages change the access sets
        self.assertEqual(count(), few)


class OnTheMapTests(MapsTestCase):
    def setUp(self):
        super().setUp()
        self.map = self.make_map()
        self.isle = self.page()

    def get(self):
        return self.client.get("/isle/")

    def test_a_page_that_no_marker_points_to_has_no_section(self):
        response = self.get()
        self.assertNotContains(response, "on-the-map")
        self.assertNotContains(response, "map-embed")  # Leaflet is not loaded

    def test_one_small_map_and_the_way_to_the_whole_one(self):
        port = self.marker(self.map, self.isle)
        response = self.get()
        self.assertContains(response, "map-embed--small", count=1)
        self.assertContains(response, f'data-marker="{port.pk}"')
        self.assertContains(response, f'href="/maps/veyra/?marker={port.pk}"')
        self.assertNotContains(response, "Also on:")

    def test_the_other_maps_are_links(self):
        atlas = self.make_map("Atlas")
        later = self.marker(self.map, self.isle)
        first = self.marker(atlas, self.isle, title="A")
        self.marker(atlas, self.isle, title="B")
        response = self.get()
        self.assertContains(response, "map-embed--small", count=1)
        self.assertContains(response, 'data-map="atlas"')  # by the title of the maps
        self.assertContains(response, f'data-marker="{first.pk}"')
        self.assertContains(response, "Also on:")
        self.assertContains(response, f'href="/maps/veyra/?marker={later.pk}"')

    def test_an_unpublished_map_is_left_out(self):
        self.marker(self.make_map("Secret", is_published=False), self.isle)
        self.assertNotContains(self.get(), "on-the-map")

    def test_a_folder_has_it_too(self):
        folder = self.page("Land", content_md="")
        self.marker(self.map, folder)
        self.assertContains(self.client.get("/land/"), "on-the-map")

    def test_off_there_is_nothing_and_no_map_is_read(self):
        self.marker(self.map, self.isle)
        with override_settings(INSTANCE_OVERRIDES={"maps_enabled": False}):
            with CaptureQueriesContext(connection) as queries:
                response = self.get()
            self.assertNotContains(response, "on-the-map")
            self.assertNotContains(response, 'data-nav="maps"')
            self.assertFalse([q for q in queries if "maps_map" in q["sql"]])


class ThumbnailTests(MapsTestCase):
    def size(self, map_):
        with map_.thumbnail.open() as stored, Image.open(stored) as image:
            return image.format, image.size

    def test_saving_a_map_makes_it(self):
        self.assertEqual(self.size(self.make_map()), ("WEBP", (480, 240)))

    def test_a_small_image_is_not_enlarged(self):
        map_ = self.make_map(image=png(100, 50))
        self.assertEqual(self.size(map_)[1], (100, 50))

    def test_a_new_image_makes_a_new_one(self):
        created = self.make_map()
        for map_ in (created, Map.objects.get(pk=created.pk)):
            former = map_.thumbnail.name
            map_.image = png(600, 600, name="other.png")
            with self.captureOnCommitCallbacks(execute=True):
                map_.save()
            self.assertNotEqual(map_.thumbnail.name, former)
            self.assertFalse(map_.thumbnail.storage.exists(former))
            self.assertEqual(self.size(map_)[1], (480, 480))
            self.assertEqual(Map.objects.get(pk=map_.pk).thumbnail, map_.thumbnail)

    def test_another_change_keeps_it(self):
        map_ = Map.objects.get(pk=self.make_map().pk)
        former = map_.thumbnail.name
        map_.title = "Veyra and its isles"
        map_.save()
        self.assertEqual(map_.thumbnail.name, former)

    def test_an_image_that_cannot_be_read_does_not_stop_the_save(self):
        with self.assertLogs("maps.thumbnails", "WARNING"):
            map_ = self.make_map(image=ContentFile(b"not an image", name="v.png"))
        self.assertFalse(map_.thumbnail)

    def test_the_migration_fills_the_maps_that_have_none(self):
        map_ = self.make_map()
        Map.objects.filter(pk=map_.pk).update(thumbnail="")
        migration = importlib.import_module("maps.migrations.0009_fill_thumbnails")
        migration.fill(apps, None)
        self.assertEqual(self.size(Map.objects.get(pk=map_.pk)), ("WEBP", (480, 240)))

    def test_a_notification_still_leads_to_the_admin(self):
        from django.contrib import admin

        map_ = self.make_map()
        self.assertEqual(
            admin.site._registry[Map].log_url(map_),
            reverse("admin:maps_map_change", args=[map_.pk]),
        )
