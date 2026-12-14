from unittest import mock

from django.test import TestCase, override_settings
from django.utils import translation

from core.utils import markdown
from core.utils.markdown import render_markdown
from maps.models import Map
from pages import nav
from pages.models import Page
from pages.utils import links_in

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
LONG = "A paragraph that is long enough to be kept in the cache. "


@override_settings(CACHES=LOCMEM)
class RenderedMarkdownIsKeptTests(TestCase):
    def test_the_same_text_is_rendered_once(self):
        with mock.patch.object(markdown, "_render", wraps=markdown._render) as render:
            first = render_markdown(LONG + "**bold**")
            second = render_markdown(LONG + "**bold**")
        self.assertEqual(first, second)
        self.assertEqual(render.call_count, 1)

    def test_gm_notes_are_kept_apart(self):
        text = LONG + "\n\n:::gm\nSecret\n:::\n"
        self.assertNotIn("Secret", render_markdown(text, gm_notes=False))
        self.assertIn("Secret", render_markdown(text, gm_notes=True))
        self.assertNotIn("Secret", render_markdown(text, gm_notes=False))

    def test_the_editor_preview_is_not_kept(self):
        with mock.patch.object(markdown, "_render", wraps=markdown._render) as render:
            render_markdown(LONG, cache=False)
            render_markdown(LONG, cache=False)
        self.assertEqual(render.call_count, 2)

    def test_a_mention_follows_the_page_it_points_to(self):
        text = LONG + "See !page:The keep:the-keep now"
        self.assertNotIn("data-page-id", render_markdown(text))  # no such page yet
        page = Page.objects.create(title="The keep", slug="the-keep")
        html = render_markdown(text)
        self.assertIn(f'data-page-id="{page.pk}"', html)
        self.assertRegex(html, r'href="(/[a-z]{2})?/the-keep/"')
        page.slug = "the-fort"  # the old slug still leads there, to the new address
        page.save()
        self.assertRegex(render_markdown(text), r'href="(/[a-z]{2})?/the-fort/"')
        page.delete()
        self.assertNotIn("data-page-id", render_markdown(text))

    def test_the_text_of_a_page_alone_does_not_empty_the_cache(self):
        page = Page.objects.create(title="The keep", slug="the-keep")
        with mock.patch.object(markdown, "_render", wraps=markdown._render) as render:
            render_markdown(LONG + "one")
            page.content_md = "changed"
            page.save()
            render_markdown(LONG + "one")
        # (Saving the page also renders its own text, for the search index: not this one.)
        ours = [c for c in render.call_args_list if c.args[0].startswith(LONG)]
        self.assertEqual(len(ours), 1)

    def test_a_slug_used_twice_does_not_break_the_page(self):
        first = Page.objects.create(title="Keep", slug="keep")
        parent = Page.objects.create(title="Region", slug="region")
        Page.objects.create(title="Keep too", slug="keep", parent=parent)
        html = render_markdown(LONG + "!page:Keep:keep")
        self.assertIn(f'data-page-id="{first.pk}"', html)  # the oldest one

    def test_mentions_cost_no_query(self):
        for i in range(8):
            Page.objects.create(title=f"P{i}", slug=f"p{i}")
        text = (
            LONG + " ".join(f"!page:P{i}:p{i}" for i in range(8)) + " !page:Gone:gone"
        )
        nav.structure()  # the first address asked builds the map of the wiki: not what is counted
        with self.assertNumQueries(0):
            render_markdown(text, cache=False)


class MissingMapTests(TestCase):
    def test_a_map_that_does_not_exist_does_not_break_the_page(self):
        self.assertIn("no-such-map", render_markdown("Here:\n\n!map:no-such-map\n"))


class MentionPunctuationTests(TestCase):
    def test_punctuation_after_a_mention_is_not_part_of_the_slug(self):
        page = Page.objects.create(title="The keep", slug="the-keep")
        for after in (".", ",", ")", "!", ";", "*"):
            with self.subTest(after=after):
                html = render_markdown(
                    f"(see !page:The keep:the-keep{after} ok", cache=False
                )
                self.assertIn(f'data-page-id="{page.pk}"', html)


class MapEmbedTests(TestCase):
    def test_the_embed_carries_its_error_message_in_the_language_of_the_reader(self):
        Map.objects.create(
            title="Veyra", slug="veyra", image="maps/v.webp", width_px=10, height_px=10
        )
        for language, message in (
            ("en", "could not be loaded"),
            ("fr", "pas pu être chargée"),
        ):
            with self.subTest(language=language), translation.override(language):
                html = render_markdown("!map:veyra", cache=False)
                self.assertIn('data-map="veyra"', html)
                self.assertIn(message, html)


class ShortcodesInCodeTests(TestCase):
    """``!page:`` and ``!map:`` written in code are shown as they are written."""

    def setUp(self):
        self.page = Page.objects.create(title="The keep", slug="the-keep")
        Map.objects.create(
            title="Veyra", slug="veyra", image="maps/v.webp", width_px=10, height_px=10
        )

    def test_code_keeps_them_as_written(self):
        for text in (
            "Write `!page:The keep:the-keep` or `!map:veyra` here.",
            "```\n!page:The keep:the-keep\n!map:veyra\n```",
            "Like this:\n\n    !page:The keep:the-keep\n    !map:veyra",
        ):
            with self.subTest(text=text):
                html = render_markdown(text, cache=False)
                self.assertNotIn("data-page-id", html)
                self.assertNotIn("map-embed", html)
                self.assertNotIn("&lt;a ", html)
                self.assertNotIn("&lt;div", html)
                self.assertEqual(list(links_in(text)), [])

    def test_a_label_keeps_its_emphasis(self):
        html = render_markdown("See !page:The *old* keep:the-keep.", cache=False)
        self.assertIn(">The <em>old</em> keep</a>", html)

    def test_a_map_on_its_line_is_not_part_of_a_paragraph(self):
        html = render_markdown("Above\n!map:veyra\nBelow", cache=False)
        self.assertRegex(html, r'<p>Above</p>\s*<div class="map-embed"')
        self.assertRegex(html, r"</div>\s*<p>Below</p>")

    def test_a_map_within_a_sentence_or_a_list(self):
        for text in ("Here !map:veyra it is", "- Here:\n!map:veyra"):
            with self.subTest(text=text):
                self.assertIn('data-map="veyra"', render_markdown(text, cache=False))

    def test_a_map_in_a_gm_note_stays_there(self):
        text = ":::gm\n!map:veyra\n:::\n\nAfter"
        self.assertNotIn("map-embed", render_markdown(text, cache=False))
        self.assertIn("map-embed", render_markdown(text, cache=False, gm_notes=True))
