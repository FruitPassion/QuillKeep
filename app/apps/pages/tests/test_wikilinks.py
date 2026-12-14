from io import StringIO

from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse

from core.utils.markdown import render_markdown
from multilingual.models import Translation
from pages import nav, wikilinks
from pages.models import Page, PageLink
from setup.tests.utils import InstanceTestCase, make_settings

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


def make(title, slug, parent=None, content=""):
    return Page.objects.create(
        title=title, slug=slug, parent=parent, content_md=content
    )


def linked_ids(html):
    return [int(part.split('"')[0]) for part in html.split('data-page-id="')[1:]]


class WikilinkSyntaxTests(InstanceTestCase):
    def setUp(self):
        self.page = make("Salt Hollow", "salt-hollow")

    def test_a_title_in_any_case_leads_to_the_page(self):
        for written in ("Salt Hollow", "salt hollow", "SALT HOLLOW", " Salt  Hollow "):
            with self.subTest(written=written):
                html = render_markdown(f"See [[{written}]].", cache=False)
                self.assertEqual(linked_ids(html), [self.page.pk])
                self.assertIn('class="wikilink"', html)
                self.assertNotIn("external-link", html)

    def test_what_is_shown(self):
        html = render_markdown("[[Salt Hollow|the harbor]]", cache=False)
        self.assertIn(">the harbor</a>", html)
        html = render_markdown("[[salt hollow]]", cache=False)
        self.assertIn(">salt hollow</a>", html)

    def test_in_a_table_the_bar_is_escaped(self):
        table = "| Place |\n| --- |\n| [[Salt Hollow\\|the harbor]] |\n"
        html = render_markdown(table, cache=False)
        self.assertEqual(linked_ids(html), [self.page.pk])
        self.assertIn(">the harbor</a>", html)

    def test_the_address_and_the_former_address_work_too(self):
        self.page.title = "Salt Harbor"
        self.page.slug = "salt-harbor"
        self.page.save()
        for written in ("salt-harbor", "salt-hollow", "Salt Hollow"):
            with self.subTest(written=written):
                html = render_markdown(f"[[{written}]]", cache=False)
                self.assertEqual(linked_ids(html), [self.page.pk])

    def test_a_link_to_a_heading(self):
        url = self.page.get_absolute_url()
        html = render_markdown("[[Salt Hollow#The old pier]]", cache=False)
        self.assertIn(f'href="{url}#the-old-pier"', html)
        self.assertIn("Salt Hollow &gt; The old pier</a>", html)

        html = render_markdown("## The old pier\n\n[[#The old pier]]", cache=False)
        self.assertIn('<h2 id="the-old-pier">', html)
        self.assertIn('href="#the-old-pier"', html)
        self.assertNotIn("data-page-id", html)
        self.assertNotIn("external-link", html)

    def test_a_page_that_does_not_exist(self):
        html = render_markdown("[[Nowhere|over there]]", cache=False)
        self.assertIn('class="wikilink--missing"', html)
        self.assertNotIn("data-page-id", html)  # no preview on hover
        self.assertIn(">over there</a>", html)
        self.assertNotIn("external-link", html)

    def test_code_is_left_as_written(self):
        for text in (
            "`[[Salt Hollow]]`",
            "```\n[[Salt Hollow]]\n```",
            "Text:\n\n    [[Salt Hollow]]\n",
            "\\[[Salt Hollow]]",
        ):
            with self.subTest(text=text):
                html = render_markdown(text, cache=False)
                self.assertNotIn("<a", html)
                self.assertIn("[[", html)

    def test_an_embedded_image_is_not_a_page(self):
        make("map.png", "map-png")
        html = render_markdown("![[map.png|300]]", cache=False)
        self.assertIn('<span class="image-missing">[map.png]</span>', html)
        self.assertNotIn("<a", html)

    def test_names_cannot_inject_markup(self):
        html = render_markdown(
            '[[<img src=x onerror=alert(1)>|"><script>x</script>]] ![[<b>x</b>]]',
            cache=False,
        )
        self.assertNotIn("<script", html)
        self.assertNotIn("<img", html)
        self.assertNotIn("<b>", html)


class SameNameTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.north = make("North", "north")
        self.south = make("South", "south")
        self.north_port = make("The Port", "port", parent=self.north)
        self.south_port = make("The Port", "port", parent=self.south)
        self.south_inn = make("Inn", "inn", parent=self.south)

    def target(self, written, source=None):
        return wikilinks.resolve(written, source.pk if source else None)

    def test_the_closest_page_wins(self):
        self.assertEqual(self.target("The Port", self.south_inn), self.south_port.pk)
        self.assertEqual(self.target("The Port", self.south), self.south_port.pk)
        self.assertEqual(self.target("The Port", self.north), self.north_port.pk)

    def test_the_oldest_when_nothing_tells_them_apart(self):
        self.assertEqual(self.target("The Port"), self.north_port.pk)

    def test_a_folder_narrows_the_choice(self):
        for written in ("South/The Port", "south/port", "/south/port"):
            with self.subTest(written=written):
                self.assertEqual(self.target(written, self.north), self.south_port.pk)
        self.assertIsNone(self.target("East/The Port"))
        self.assertIsNone(self.target("/The Port"))  # none at the root

    def test_the_rendered_page_is_the_point_of_view(self):
        self.south_inn.content_md = "[[The Port]]"
        self.south_inn.save()
        response = self.client.get(self.south_inn.get_absolute_url())
        self.assertContains(response, f'data-page-id="{self.south_port.pk}"')

    def test_what_the_editor_inserts(self):
        self.assertEqual(wikilinks.link_target(self.south_inn.pk), "Inn")
        written = wikilinks.link_target(self.south_port.pk)
        self.assertEqual(written, "/south/port|The Port")
        self.assertEqual(
            self.target(written.split("|")[0], self.north), self.south_port.pk
        )

    def test_a_title_the_brackets_cannot_hold_is_written_as_a_path(self):
        page = make("Room #2 [old]", "room-2")
        self.assertEqual(wikilinks.link_target(page.pk), "/room-2|Room #2 (old)")


class RecordedLinkTests(InstanceTestCase):
    def links(self, page):
        return list(
            PageLink.objects.filter(from_page=page)
            .order_by("pk")
            .values_list("to_page_id", "target_slug", "target_title", "label")
        )

    def test_links_are_recorded(self):
        guild = make("Lantern Guild", "guild")
        page = make(
            "Story",
            "story",
            content="[[lantern guild|them]] ![[x.png]] `[[In code]]` [[#Here]] "
            "[[Lost Tower]] !page:Old:guild",
        )
        self.assertEqual(
            self.links(page),
            [
                (guild.pk, "guild", "", "Old"),
                (guild.pk, "guild", "lantern guild", "them"),
                (None, "lost-tower", "Lost Tower", "Lost Tower"),
            ],
        )

    def test_links_of_gm_notes_are_not_recorded_nor_shown(self):
        make("Secret", "secret")
        page = make(
            "Story",
            "story",
            content=":::gm\n[[Secret]]\n:::\n\n!!! gm\n    [[Secret]]\n\nPublic.",
        )
        self.assertEqual(self.links(page), [])
        html = render_markdown(page.content_md, source=page.pk)
        self.assertNotIn("Secret", html)

    def test_a_wanted_page_is_linked_once_it_exists(self):
        page = make("Story", "story", content="[[Lost Tower]] [[Éowyn]]")
        tower = make("Lost Tower", "the-tower")
        eowyn = make("Éowyn", "eowyn")
        self.assertEqual([row[0] for row in self.links(page)], [tower.pk, eowyn.pk])

    def test_links_follow_a_renamed_title(self):
        tower = make("Tower", "tower")
        page = make("Story", "story", content="[[Tower]] [[Keep]]")
        tower.title = "Keep"
        tower.save()
        self.assertEqual([row[0] for row in self.links(page)], [tower.pk, tower.pk])

    def test_the_rebuild_command(self):
        tower = make("Tower", "tower")
        page = make("Story", "story", content="[[Tower]]")
        PageLink.objects.all().delete()
        call_command("rebuild_page_links", stdout=StringIO())
        self.assertEqual([row[0] for row in self.links(page)], [tower.pk])


@override_settings(CACHES=LOCMEM)
class WikilinkCacheTests(InstanceTestCase):
    text = "A paragraph that is long enough to be kept in the cache: [[The Keep]]."

    def test_a_link_follows_the_title_of_its_page(self):
        self.assertNotIn("data-page-id", render_markdown(self.text))
        page = make("The Keep", "keep-1")
        self.assertIn(f'data-page-id="{page.pk}"', render_markdown(self.text))
        page.title = "The Fort"
        page.save()
        self.assertNotIn("data-page-id", render_markdown(self.text))

    def test_links_cost_no_query_of_their_own(self):
        for i in range(8):
            make(f"P{i}", f"p{i}")
        nav.structure()
        text = " ".join(f"[[P{i}]]" for i in range(8)) + " [[Gone]]"
        with self.assertNumQueries(0):
            render_markdown(text, cache=False)


class TranslatedTitleTests(InstanceTestCase):
    def test_names_are_looked_up_in_the_main_language(self):
        make_settings(multilingual_enabled=True)
        page = make("Tower", "tower")
        Translation.objects.create(
            content_type=ContentType.objects.get_for_model(Page),
            object_id=page.pk,
            language="fr",
            data={"title": "Donjon"},
        )
        self.assertEqual(wikilinks.resolve("Tower"), page.pk)
        self.assertIsNone(wikilinks.resolve("Donjon"))


class EditorEndpointTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.client.force_login(
            User.objects.create_user("gm", password="x", is_staff=True)
        )

    def test_the_targets_tell_what_to_insert(self):
        region = make("Region", "region")
        make("Port", "port", parent=region)
        make("Port", "old-port")
        pages = self.client.get(reverse("easymde-targets")).json()["pages"]
        self.assertEqual(
            sorted((p["path"], p["link"]) for p in pages),
            [
                ("old-port", "/old-port|Port"),
                ("region", "Region"),
                ("region/port", "/region/port|Port"),
            ],
        )

    def test_the_preview_reads_links_from_the_edited_page(self):
        north, south = make("North", "north"), make("South", "south")
        make("Port", "port", parent=north)
        port = make("Port", "port", parent=south)
        response = self.client.post(
            reverse("easymde-preview"), {"text": "[[Port]]", "page": str(south.pk)}
        )
        self.assertEqual(linked_ids(response.json()["html"]), [port.pk])
