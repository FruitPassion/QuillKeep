import re
import tempfile
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from campaigns.models import Campaign
from core.demo import world
from core.utils.markdown import render_markdown
from maps.models import Map
from pages.models import Page, Relation
from setup.tests.utils import InstanceTestCase
from timeline.models import Calendar, CalendarEntry, Era

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)")


class SeedDemoTests(InstanceTestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        override = override_settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)

    def seed(self, *args):
        call_command("seed_demo", *args, stdout=StringIO())

    def test_creates_a_world_of_about_a_hundred_pages(self):
        self.seed()
        self.assertEqual(Page.objects.count(), len(world.PAGES))
        self.assertGreaterEqual(Page.objects.count(), 90)
        self.assertEqual(
            Page.objects.get(slug="maren-ashgrove").parent.slug, "lantern-guild"
        )
        self.assertEqual(Calendar.objects.get().year_length(), 240)
        self.assertEqual(Campaign.objects.get().sessions.count(), len(world.SESSIONS))
        self.assertEqual(
            CalendarEntry.objects.count(), len(world.ENTRIES) + len(world.SESSION_DATES)
        )
        self.assertEqual(Relation.objects.count(), len(world.RELATIONS))
        self.assertEqual(Era.objects.count(), len(world.ERAS))

    def test_the_map_has_its_image_and_markers_inside_it(self):
        self.seed()
        island = Map.objects.get(slug="veyra")
        with island.image.open() as image:
            self.assertTrue(image.read(4))
        markers = list(island.markers.all())
        self.assertEqual(len(markers), len(world.MARKERS))
        for marker in markers:
            self.assertTrue(0 < marker.x < island.width_px, marker.title)
            self.assertTrue(0 < marker.y < island.height_px, marker.title)
            self.assertIsNotNone(marker.page_id, marker.title)

    @override_settings(INSTANCE_OVERRIDES={"maps_enabled": False})
    def test_without_the_maps_module_there_is_no_map_nor_shortcode(self):
        self.seed()
        self.assertFalse(Map.objects.exists())
        self.assertNotIn("!map:", Page.objects.get(slug="isle-of-veyra").content_md)

    def test_page_mentions_all_resolve(self):
        self.seed()
        for page in Page.objects.all():
            html = render_markdown(page.content_md)
            self.assertNotIn(
                "wikilink--missing", html, page.slug
            )  # a link to a missing page
            self.assertNotIn("map-missing", html, page.slug)

    def test_every_link_names_a_page_of_the_world_gm_notes_included(self):
        titles = {title.lower() for _, title, *_ in world.PAGES}
        texts = [(page[0], page[7]) for page in world.PAGES]
        texts += [(f"session {s[0]}", s[2]) for s in world.SESSIONS]
        for name, text in texts:
            for target in WIKILINK_RE.findall(text):
                self.assertIn(target.strip().lower(), titles, f"{name}: [[{target}]]")

    def test_titles_and_addresses_are_unique_and_parents_come_first(self):
        slugs = [page[0] for page in world.PAGES]
        self.assertEqual(len(slugs), len(set(slugs)))
        titles = [page[1].lower() for page in world.PAGES]
        self.assertEqual(len(titles), len(set(titles)))
        for index, (slug, _title, _group, _kind, parent, *_rest) in enumerate(
            world.PAGES
        ):
            if parent:
                self.assertIn(parent, slugs[:index], slug)

    def test_dates_are_in_order(self):
        for title, start, end, *_ in world.ENTRIES:
            if end:
                self.assertLess(start, end, title)
        for name, _abbrev, _color, start, end in world.ERAS:
            if end:
                self.assertLess(start, end, name)

    def test_the_sessions_are_on_the_calendar_and_the_lives_have_an_end(self):
        self.seed()
        numbers = {number for number, *_ in world.SESSIONS}
        self.assertEqual(set(world.SESSION_DATES), numbers)
        self.assertEqual(
            CalendarEntry.objects.exclude(session=None).count(), len(numbers)
        )
        lives = CalendarEntry.objects.filter(
            page__type=Page.TYPE_PERSON, span__end__isnull=False
        )
        self.assertGreaterEqual(lives.count(), 2)

    def test_refuses_a_wiki_that_already_has_pages(self):
        Page.objects.create(title="Mine", slug="mine")
        with self.assertRaises(CommandError):
            self.seed()
        self.assertEqual(Page.objects.count(), 1)
        self.seed("--force")
        self.assertEqual(Page.objects.count(), len(world.PAGES) + 1)
