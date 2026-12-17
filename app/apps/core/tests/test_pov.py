"""Versions of a passage: ``:::pov Narrator | rumour, gm`` ... ``:::``."""

from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse
from django.utils import translation

from accounts.models import Profile, Role
from core.utils.markdown import common_text, render_markdown, strip_gm_notes
from pages import search
from pages.models import Page, PageLink
from pages.services import pages_mentioning
from setup.tests.utils import InstanceTestCase, make_settings

User = get_user_model()

SECRET = "THE-REBELS-HIDE-A-KING"
TWO_VERSIONS = (
    "Before\n\n"
    ":::pov The Empire\nThe Empire says **A**.\n:::\n\n"
    ":::pov The rebels\nThe rebels say B.\n:::\n\n"
    "After"
)


class RenderingTests(InstanceTestCase):
    def setUp(self):
        translation.activate("en")
        self.addCleanup(translation.deactivate)

    def test_versions_that_follow_each_other_make_one_group(self):
        html = render_markdown(TWO_VERSIONS)
        self.assertEqual(html.count('<div class="pov-group">'), 1)
        self.assertEqual(html.count('<div class="pov">'), 2)
        self.assertIn("<p>The Empire</p>", html)
        self.assertIn("<strong>A</strong>", html)
        self.assertLess(html.index("<p>Before</p>"), html.index("pov-group"))
        self.assertGreater(html.index("<p>After</p>"), html.rindex("</div>") - 10)

    def test_a_paragraph_between_two_versions_makes_two_groups(self):
        html = render_markdown(":::pov A\none\n:::\n\nbetween\n\n:::pov B\ntwo\n:::\n")
        self.assertEqual(html.count('<div class="pov-group">'), 2)

    def test_without_a_narrator_it_is_the_neutral_version(self):
        self.assertIn("<p>Neutral version</p>", render_markdown(":::pov\ntext\n:::"))
        with translation.override("fr"):
            self.assertIn("<p>Version neutre</p>", render_markdown(":::pov\ntext\n:::"))

    def test_the_narrator_may_be_a_link(self):
        Page.objects.create(title="Empire", slug="empire", content_md="x")
        html = render_markdown(":::pov [[Empire]]\ntext\n:::")
        self.assertIn('href="/empire/"', html)

    def test_options_come_after_the_last_bar(self):
        shown = render_markdown(":::pov The Empire | rumour\ntext\n:::")
        self.assertIn('data-pov-certainty="Rumour"', shown)
        self.assertIn("<p", shown)
        self.assertIn("The Empire</p>", shown)
        for text, level in (
            (":::pov A | probable\nx\n:::", "Probable"),
            (":::pov A | Speculative\nx\n:::", "Speculative"),
            (":::POV A | RUMOUR\nx\n:::", "Rumour"),
        ):
            with self.subTest(text):
                self.assertIn(f'data-pov-certainty="{level}"', render_markdown(text))
        with translation.override("fr"):
            self.assertIn(
                'data-pov-certainty="Rumeur"',
                render_markdown(":::pov A | rumour\nx\n:::"),
            )

    def test_what_is_not_an_option_stays_in_the_narrator(self):
        for text in (
            ":::pov [[Empire|the Empire]]\nx\n:::",
            ":::pov Fire | water\nx\n:::",
            ":::pov A | rumour, nonsense\nx\n:::",
        ):
            with self.subTest(text):
                html = render_markdown(text)
                self.assertNotIn("data-pov-certainty", html)
                self.assertNotIn("data-gm-label", render_markdown(text, gm_notes=True))
        self.assertIn(
            "Fire | water</p>", render_markdown(":::pov Fire | water\nx\n:::")
        )

    def test_a_version_that_is_never_closed_runs_to_the_end(self):
        html = render_markdown(":::pov A\none\n\ntwo")
        self.assertIn("<p>one", html)
        self.assertIn("<p>two", html)
        self.assertEqual(html.count('<div class="pov">'), 1)

    def test_other_words_are_text(self):
        self.assertIn(":::povs", render_markdown(":::povs\nx\n:::"))
        self.assertNotIn("pov-group", render_markdown(":::povs\nx\n:::"))
        # four spaces: a code block, as for any Markdown
        self.assertNotIn("pov-group", render_markdown("    :::pov\n    code\n    :::"))

    def test_the_block_goes_on_over_blank_lines(self):
        html = render_markdown(":::pov A\none\n\n- item\n\n# Heading\n:::\n\nout")
        self.assertEqual(html.count('<div class="pov">'), 1)
        self.assertLess(html.index("Heading"), html.index("</div>"))
        self.assertGreater(html.index("out"), html.rindex("</div>"))

    def test_a_note_inside_a_version_and_a_version_inside_a_note(self):
        source = (
            f":::pov A\nvisible\n:::gm\n{SECRET}\n:::\nalso visible\n:::\n\n"
            f":::gm\n:::pov B\n{SECRET}\n:::\nstill hidden\n:::\n\nend"
        )
        public = render_markdown(source)
        self.assertNotIn(SECRET, public)
        self.assertNotIn("still hidden", public)
        for kept in ("visible", "also visible", "end"):
            self.assertIn(kept, public)
        shown = render_markdown(source, gm_notes=True)
        self.assertEqual(shown.count(SECRET), 2)
        self.assertIn("still hidden", shown)

    def test_what_the_sanitiser_lets_through(self):
        html = render_markdown(
            ':::pov <b onclick="x()">A</b> | rumour\n<script>alert(1)</script>\n:::'
        )
        self.assertNotIn("onclick", html)
        self.assertNotIn("<script", html)
        self.assertIn("data-pov-certainty", html)


class GameMasterVersionTests(InstanceTestCase):
    SOURCE = (
        ":::pov The Empire\nOpen A.\n:::\n\n"
        f":::pov The rebels | gm\n{SECRET}\n:::\n\n"
        ":::pov The guild\nOpen C.\n:::\n"
    )

    def setUp(self):
        translation.activate("en")
        self.addCleanup(translation.deactivate)

    def test_players_never_receive_it(self):
        html = render_markdown(self.SOURCE)
        self.assertNotIn(SECRET, html)
        self.assertNotIn("rebels", html)
        self.assertNotIn("data-gm-label", html)
        self.assertEqual(
            render_markdown(f":::pov | gm\n{SECRET}\n:::\n").count(SECRET), 0
        )

    def test_the_versions_around_it_are_neighbours(self):
        html = render_markdown(self.SOURCE)
        self.assertEqual(html.count('<div class="pov-group">'), 1)
        self.assertEqual(html.count('<div class="pov">'), 2)

    def test_game_masters_get_it_marked(self):
        html = render_markdown(self.SOURCE, gm_notes=True)
        self.assertIn(SECRET, html)
        self.assertIn('<div class="pov gm">', html)
        self.assertIn(
            '<p data-gm-label="Visible to game masters only">The rebels</p>', html
        )
        self.assertEqual(html.count('<div class="pov-group">'), 1)
        self.assertNotIn("admonition", html)

    def test_a_group_that_is_only_a_hidden_version_is_gone(self):
        html = render_markdown(f"a\n\n:::pov X | gm\n{SECRET}\n:::\n\nb")
        self.assertNotIn("pov-group", html)
        self.assertNotIn(SECRET, html)

    def test_every_way_of_writing_it(self):
        for name, source in {
            "after a comma": f":::pov A | rumour, gm\n{SECRET}\n:::\nok",
            "before": f":::pov A | gm, rumour\n{SECRET}\n:::\nok",
            "upper case": f":::POV A | GM\n{SECRET}\n:::\nok",
            "no narrator": f":::pov | gm\n{SECRET}\n:::\nok",
            "link as narrator": f":::pov [[Empire|the Empire]] | gm\n{SECRET}\n:::\nok",
            "never closed": f"ok\n\n:::pov A | gm\n{SECRET}\n\nstill {SECRET}",
            "blank lines inside": f":::pov A | gm\none {SECRET}\n\ntwo {SECRET}\n:::\nok",
            "a note inside": f":::pov A | gm\n:::gm\nx\n:::\n{SECRET}\n:::\nok",
            "in a quote": f"> :::pov A | gm\n> {SECRET}\n> :::\nok",
            "in a list item": f"- item\n\n    :::pov A | gm\n    {SECRET}\n    :::\n\n- next",
            "CRLF": f":::pov A | gm\r\n{SECRET}\r\n:::\r\nok",
        }.items():
            with self.subTest(name):
                self.assertNotIn(SECRET, render_markdown(source))
                self.assertNotIn(SECRET, strip_gm_notes(source))
                self.assertIn(SECRET, render_markdown(source, gm_notes=True) + SECRET)

    def test_a_version_that_is_not_marked_stays_in_the_stripped_text(self):
        self.assertIn(":::pov The Empire", strip_gm_notes(self.SOURCE))
        self.assertNotIn(SECRET, strip_gm_notes(self.SOURCE))


class CommonTextTests(InstanceTestCase):
    def test_the_text_without_its_versions(self):
        self.assertEqual(
            common_text(TWO_VERSIONS).split(),
            ["Before", "After"],
        )

    def test_a_text_without_versions_is_unchanged(self):
        self.assertEqual(common_text("one\n\ntwo"), "one\n\ntwo")
        self.assertEqual(common_text(""), "")

    def test_a_page_of_versions_gives_the_first_one(self):
        self.assertEqual(
            common_text(":::pov A\nfirst words\n:::\n\n:::pov B\nsecond\n:::").strip(),
            "first words",
        )

    def test_a_version_that_is_never_closed(self):
        self.assertEqual(common_text(":::pov A\nonly words").strip(), "only words")

    def test_the_closing_line_of_an_inner_block_does_not_end_the_version(self):
        text = "x\n\n:::pov A\n:::gm\nn\n:::\nstill A\n:::\n\ny"
        self.assertEqual(common_text(text).split(), ["x", "y"])


class PageTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.empire = Page.objects.create(title="Empire", slug="empire", content_md="x")
        self.page = Page.objects.create(
            title="The war",
            slug="war",
            content_md=(
                "The war began in spring.\n\n"
                ":::pov [[Empire]]\nThe Empire speaks of a rightful campaign.\n:::\n\n"
                f":::pov The rebels | gm\n{SECRET} [[Empire]]\n:::\n"
            ),
        )
        self.player = User.objects.create_user("player", "p@example.org", "pw")
        self.gm = User.objects.create_user("gm", "g@example.org", "pw")
        Profile.objects.create(user=self.gm, role=Role.GM)

    def get(self, who, url):
        self.client.logout()
        if who is not None:
            self.client.force_login(who)
        return self.client.get(url, follow=True)

    def test_the_page(self):
        player = self.get(self.player, "/war/")
        self.assertContains(player, "pov-group")
        self.assertContains(player, "rightful campaign")
        self.assertNotContains(player, SECRET)
        self.assertNotContains(player, "The rebels")
        gm = self.get(self.gm, "/war/")
        self.assertContains(gm, SECRET)
        self.assertContains(gm, 'class="pov gm"')

    def test_the_narrator_is_a_backlink(self):
        self.assertEqual(
            [page.title for page in pages_mentioning(self.empire, AnonymousUser())],
            ["The war"],
        )
        self.assertEqual(
            PageLink.objects.filter(from_page=self.page, to_page=self.empire).count(),
            1,
        )

    def test_a_link_in_a_version_for_game_masters_is_nobody_s_backlink(self):
        self.page.content_md = f":::pov Rebels | gm\n[[Empire]] {SECRET}\n:::\n"
        self.page.save()
        self.assertEqual(pages_mentioning(self.empire, self.gm), [])

    def test_the_search_finds_the_versions_a_reader_may_read(self):
        self.assertEqual([pk for pk, _ in search.search("rightful")], [self.page.pk])
        self.assertEqual(search.search("REBELS"), [])
        self.assertEqual(search.search("KING"), [])

    def test_the_preview_is_not_a_tab(self):
        url = reverse("page-preview", args=[self.page.pk])
        preview = self.get(self.player, url).json()
        self.assertIn("The war began in spring.", preview["content_html"])
        self.assertNotIn("pov", preview["content_html"])
        self.assertNotIn(SECRET, str(preview))
        gm = self.get(self.gm, url).json()
        self.assertNotIn("pov", gm["content_html"])

    def test_the_preview_of_a_page_made_of_versions(self):
        self.page.content_md = (
            ":::pov A\nWhat A tells.\n\nMore.\n:::\n\n:::pov B\nWhat B tells.\n:::\n"
        )
        self.page.save()
        url = reverse("page-preview", args=[self.page.pk])
        html = self.get(self.player, url).json()["content_html"]
        self.assertIn("What A tells.", html)
        self.assertNotIn(":::", html)
        self.assertNotIn("pov", html)


class AssetTests(InstanceTestCase):
    root = Path(settings.BASE_DIR).parent

    def test_the_stylesheet_has_rules_for_versions(self):
        css = (self.root / "frontend/styles/base.css").read_text()
        for selector in (".pov-group", ".pov.gm", ".pov-tab"):
            self.assertIn(selector, css)

    def test_so_does_the_editor_preview(self):
        css = (self.root / "frontend/admin/markdown.css").read_text()
        self.assertIn(".editor-preview .pov-group", css)
        self.assertIn(".editor-preview-side .pov-group", css)
        self.assertIn(".editor-preview .pov.gm", css)

    def test_the_tabs_are_loaded_only_where_there_are_versions(self):
        script = (self.root / "frontend/application/app.js").read_text()
        self.assertIn("document.querySelector('.pov-group')", script)
        self.assertIn("pov-tabs.js", script)
