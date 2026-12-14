import tempfile
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from campaigns.models import Campaign
from core.utils.markdown import render_markdown
from maps.models import Map
from pages.models import Page
from timeline.models import Calendar, CalendarEntry


class SeedDemoTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        override = override_settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)

    def seed(self, *args):
        call_command("seed_demo", *args, stdout=StringIO())

    def test_creates_a_small_world(self):
        self.seed()
        self.assertEqual(Page.objects.count(), 8)
        self.assertEqual(
            Page.objects.get(slug="maren-ashgrove").parent.slug, "lantern-guild"
        )
        self.assertEqual(Calendar.objects.get().year_length(), 240)
        self.assertEqual(Campaign.objects.get().sessions.count(), 1)
        self.assertEqual(CalendarEntry.objects.count(), 3)

    def test_the_map_has_its_image_and_markers_inside_it(self):
        self.seed()
        island = Map.objects.get(slug="veyra")
        with island.image.open() as image:
            self.assertTrue(image.read(4))
        markers = list(island.markers.all())
        self.assertEqual(len(markers), 3)
        for marker in markers:
            self.assertTrue(0 < marker.x < island.width_px, marker.title)
            self.assertTrue(0 < marker.y < island.height_px, marker.title)
            self.assertIsNotNone(marker.page_id, marker.title)

    def test_page_mentions_all_resolve(self):
        self.seed()
        for page in Page.objects.all():
            html = render_markdown(page.content_md)
            self.assertNotIn(
                "wikilink--missing", html, page.slug
            )  # a link to a missing page
            self.assertNotIn("map-missing", html, page.slug)

    def test_refuses_a_wiki_that_already_has_pages(self):
        Page.objects.create(title="Mine", slug="mine")
        with self.assertRaises(CommandError):
            self.seed()
        self.assertEqual(Page.objects.count(), 1)
        self.seed("--force")
        self.assertEqual(Page.objects.count(), 9)
