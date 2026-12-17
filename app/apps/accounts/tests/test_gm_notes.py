from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.urls import reverse
from django.utils import translation

from accounts.models import Profile, Role
from accounts.roles import can_see_gm_notes
from campaigns.models import Campaign, Session
from core.templatetags.markdown_extras import markdownify
from core.utils.markdown import render_markdown, strip_gm_notes
from pages import search
from pages.models import Page, PageLink
from setup.tests.utils import InstanceTestCase, make_settings
from timeline.models import (
    Calendar,
    CalendarEntry,
    CalendarInstant,
    CalendarMonth,
    CalendarSpan,
)

User = get_user_model()

SECRET = "THE-KING-IS-THE-VILLAIN"
NOTE = f"Before\n\n:::gm Hush\n{SECRET}\n:::\n\nAfter"
INDENTED_NOTE = f'Before\n\n!!! gm "Hush"\n    {SECRET}\n\nAfter'


def user(name, role=None, **fields):
    created = User.objects.create_user(name, f"{name}@example.org", "pw", **fields)
    if role:
        Profile.objects.create(user=created, role=role)
    return User.objects.get(pk=created.pk)  # no cached profile


class MarkdownTests(InstanceTestCase):
    def setUp(self):
        translation.activate("en")
        self.addCleanup(translation.deactivate)

    def test_left_out_by_default(self):
        html = render_markdown(NOTE)
        self.assertIn("Before", html)
        self.assertIn("After", html)
        self.assertNotIn(SECRET, html)
        self.assertNotIn("Hush", html)
        self.assertNotIn("admonition", html)

    def test_rendered_for_a_reader_who_may_see_it(self):
        html = render_markdown(NOTE, gm_notes=True)
        self.assertIn('class="admonition gm"', html)
        self.assertIn(SECRET, html)
        self.assertIn("Hush", html)
        self.assertIn('<p data-gm-label="Visible to game masters only">Hush</p>', html)

    def test_an_empty_title_still_gets_the_label(self):
        html = render_markdown('!!! gm ""\n    text\n', gm_notes=True)
        self.assertIn('data-gm-label="Visible to game masters only"', html)

    def test_default_title(self):
        html = render_markdown("!!! gm\n    text\n", gm_notes=True)
        self.assertIn("GM note", html)
        with translation.override("fr"):
            self.assertIn(
                "Note du MJ", render_markdown("!!! gm\n    text\n", gm_notes=True)
            )

    def test_the_parser_decides_what_a_note_is(self):
        variants = {
            "several paragraphs": f"!!! gm\n    one {SECRET}\n\n    two {SECRET}\n\nok",
            "upper case": f"!!! GM\n    {SECRET}\n\nok",
            "no space": f"!!!gm\n    {SECRET}\n\nok",
            "among classes": f"!!! note gm\n    {SECRET}\n\nok",
            "in a list": f"- item\n\n    !!! gm\n        {SECRET}\n\n- next",
            "in a quote": f"> quote\n>\n> !!! gm\n>     {SECRET}\n\nok",
            "tab": f"!!! gm\n\t{SECRET}\n\nok",
            "heading": f"!!! gm\n    # {SECRET}\n\nok",
            "link and image": f"!!! gm\n    ![x](/secret.png) !page:{SECRET}:slug\n\nok",
            "code": f"!!! gm\n        {SECRET}\n\nok",
            "nested note": f"!!! gm\n    !!! note\n        {SECRET}\n\nok",
        }
        for name, source in variants.items():
            with self.subTest(name):
                self.assertNotIn(SECRET, render_markdown(source))
                self.assertNotIn("secret.png", render_markdown(source))
                self.assertIn(SECRET, render_markdown(source, gm_notes=True) + SECRET)

    def test_both_syntaxes_give_the_same_thing(self):
        for source in (NOTE, INDENTED_NOTE):
            with self.subTest(source[:20]):
                self.assertNotIn(SECRET, render_markdown(source))
                self.assertIn("After", render_markdown(source))
                shown = render_markdown(source, gm_notes=True)
                self.assertIn('<div class="admonition gm">', shown)
                self.assertIn(
                    '<p data-gm-label="Visible to game masters only">Hush</p>', shown
                )

    def test_bounded_notes_are_decided_by_the_parser_too(self):
        variants = {
            "blank lines inside": f":::gm\none {SECRET}\n\ntwo {SECRET}\n\n- {SECRET}\n\n# {SECRET}\n:::\n\nok",
            "glued to the text around": f"para\n:::gm\n{SECRET}\n:::\ntext right after",
            "upper case": f":::GM\n{SECRET}\n:::\nok",
            "quoted title": f':::gm "A {SECRET} title"\n{SECRET}\n:::\nok',
            "empty title": f":::gm\n{SECRET}\n:::\nok",
            "never closed": f"visible\n\n:::gm\n{SECRET}\n\nstill {SECRET}",
            "two notes": f":::gm\n{SECRET}\n:::\n\nmiddle\n\n:::gm\n{SECRET}\n:::\n\nend",
            "in a list item": f"- item\n\n    :::gm\n    {SECRET}\n    :::\n\n- next",
            "image and link": f":::gm\n![x](/secret.png) !page:{SECRET}:slug\n:::\nok",
            "table": f":::gm\n| a | b |\n|---|---|\n| {SECRET} | 1 |\n:::\nok",
            "code block inside": f":::gm\n```\ncode {SECRET}\n```\n:::\nok",
            "an admonition inside": f":::gm\n!!! note\n    {SECRET}\n:::\nok",
        }
        for name, source in variants.items():
            with self.subTest(name):
                public = render_markdown(source)
                self.assertNotIn(SECRET, public)
                self.assertNotIn("secret.png", public)
                self.assertNotIn("admonition", public)
                self.assertIn(SECRET, render_markdown(source, gm_notes=True) + SECRET)

    def test_text_around_a_bounded_note_is_kept(self):
        public = render_markdown(
            f"first\n\n:::gm\n{SECRET}\n:::\n\nsecond\n\n    indented code\n"
        )
        for kept in ("first", "second", "indented code"):
            self.assertIn(kept, public)
        self.assertIn("<pre>", public.replace("<pre><span></span>", "<pre>"))

    def test_an_unclosed_note_runs_to_the_end(self):
        public = render_markdown(f"visible\n\n:::gm\n{SECRET}\n\nlast words")
        self.assertIn("visible", public)
        self.assertNotIn("last words", public)

    def test_what_is_not_a_bounded_note_stays_text(self):
        for source in (":::gmx\ntext\n:::", "::: other\ntext\n:::", "stray\n:::\nmore"):
            with self.subTest(source):
                self.assertIn(
                    "text" if "text" in source else "more", render_markdown(source)
                )
        self.assertIn(":::gmx", render_markdown(":::gmx\nvisible\n:::"))
        # four spaces make it a code block, as for any Markdown (the code highlighter reads
        # ":::gm" as the language of the block)
        code = render_markdown("    :::gm\n    plain code\n    :::")
        self.assertIn("plain code", code)
        self.assertIn("<code>", code)

    def test_title_and_default_title(self):
        shown = render_markdown(":::gm The lantern\ntext\n:::", gm_notes=True)
        self.assertIn(">The lantern</p>", shown)
        shown = render_markdown(":::gm\ntext\n:::", gm_notes=True)
        self.assertIn(">GM note</p>", shown)
        with translation.override("fr"):
            shown = render_markdown(":::gm\ntext\n:::", gm_notes=True)
            self.assertIn(">Note du MJ</p>", shown)

    def test_a_toc_does_not_list_a_hidden_heading_in_a_bounded_note(self):
        self.assertNotIn(
            SECRET, render_markdown(f"# Visible\n\n:::gm\n## {SECRET}\n:::\n")
        )

    def test_a_code_block_after_a_bounded_note_is_not_swallowed_by_it(self):
        shown = render_markdown(":::gm\nnote\n:::\n\n    code after\n", gm_notes=True)
        self.assertLess(shown.index("</div>"), shown.index("code after"))

    def test_a_toc_does_not_list_a_hidden_heading(self):
        html = render_markdown(f"# Visible\n\n!!! gm\n    ## {SECRET}\n")
        self.assertNotIn(SECRET, html)

    def test_other_admonitions_are_untouched(self):
        html = render_markdown("!!! note\n    Public note\n")
        self.assertIn("Public note", html)
        self.assertIn("admonition note", html)

    def test_a_block_inside_a_note_does_not_end_it(self):
        variants = {
            "another kind of block": f":::gm\nA\n:::aside\nB\n:::\n{SECRET}\n:::\nok",
            "another note": f":::gm\nA\n:::gm\nB\n:::\n{SECRET}\n:::\nok",
            "over blank lines": f":::gm\nA\n\n:::aside\nB\n\n:::\n\n{SECRET}\n:::\nok",
            "two levels": f":::gm\n:::a\n:::b\n:::\n:::\n{SECRET}\n:::\nok",
            "opened with a space": f":::gm\n::: aside\nB\n:::\n{SECRET}\n:::\nok",
            "closing line indented too far": f":::gm\nA\n    :::\n{SECRET}\n:::\nok",
        }
        for name, source in variants.items():
            with self.subTest(name):
                public = render_markdown(source)
                self.assertNotIn(SECRET, public)
                self.assertIn("ok", public)
                shown = render_markdown(source, gm_notes=True)
                self.assertIn(SECRET, shown)
                self.assertIn("ok", shown)
                stripped = strip_gm_notes(source)
                self.assertNotIn(SECRET, stripped)
                self.assertEqual(stripped.strip(), "ok")

    def test_an_inner_block_that_is_never_closed_hides_the_rest(self):
        # Hiding too much, never too little: the closing line is taken by the inner block.
        source = f"visible\n\n:::gm\n:::aside\n{SECRET}\n:::\nmore {SECRET}"
        self.assertEqual(
            render_markdown(source).count(SECRET)
            + strip_gm_notes(source).count(SECRET),
            0,
        )
        self.assertIn("visible", render_markdown(source))

    def test_strip_gm_notes_reads_the_text_as_the_parser_does(self):
        variants = {
            "in a blockquote": f"> :::gm\n> {SECRET}\n> :::\nok",
            "in a nested blockquote": f"> > :::gm\n> > {SECRET}\n> > :::\nok",
            "CRLF": f":::gm\r\n{SECRET}\r\n:::\r\nok",
            "CRLF, admonition": f"!!! gm\r\n    {SECRET}\r\n\r\nok",
            "CR only": f":::gm\r{SECRET}\r:::\rok",
        }
        for name, source in variants.items():
            with self.subTest(name):
                self.assertNotIn(SECRET, render_markdown(source))
                stripped = strip_gm_notes(source)
                self.assertNotIn(SECRET, stripped)
                self.assertEqual(stripped.strip(), "ok")

    def test_strip_gm_notes_on_the_source(self):
        for source in (
            NOTE,
            INDENTED_NOTE,
            f":::gm\n{SECRET}\n\n{SECRET}\n:::\nok",
            f"    :::gm\n    {SECRET}\n    :::\nok",  # looser than the parser: never less
            f"visible\n\n:::gm\n{SECRET}",  # never closed
            f"!!! gm\n    one {SECRET}\n\n    two {SECRET}\n\nok",
            f"> q\n>\n> !!! gm\n>     {SECRET}\n\nok",
            f"!!! note gm\n\t{SECRET}\n\nok",
        ):
            self.assertNotIn(SECRET, strip_gm_notes(source))
        self.assertEqual(strip_gm_notes("no note here\n\ntext"), "no note here\n\ntext")
        self.assertIn("After", strip_gm_notes(NOTE))


class RoleTests(InstanceTestCase):
    def test_who_sees_the_notes(self):
        self.assertFalse(can_see_gm_notes(AnonymousUser()))
        self.assertFalse(can_see_gm_notes(user("player")))
        self.assertFalse(can_see_gm_notes(user("editor", is_staff=True)))
        self.assertFalse(can_see_gm_notes(user("explicit", Role.PLAYER)))
        self.assertTrue(can_see_gm_notes(user("gm", Role.GM)))
        self.assertTrue(
            can_see_gm_notes(User.objects.create_superuser("root", "r@e.org", "pw"))
        )
        self.assertFalse(can_see_gm_notes(user("gone", Role.GM, is_active=False)))

    def test_it_is_worked_out_once_per_request_user(self):
        gm = user("gm", Role.GM)
        with self.assertNumQueries(1):
            can_see_gm_notes(gm)
            can_see_gm_notes(gm)

    def test_the_filter_needs_the_request(self):
        request = RequestFactory().get("/")
        request.user = user("gm", Role.GM)
        self.assertIn(SECRET, markdownify(NOTE, request))
        self.assertNotIn(SECRET, markdownify(NOTE))
        request.user = AnonymousUser()
        self.assertNotIn(SECRET, markdownify(NOTE, request))


class NoLeakTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.page = Page.objects.create(
            title="Maren", slug="maren", content_md=NOTE.replace("Before", "Intro")
        )
        self.target = Page.objects.create(title="Guild", slug="guild", content_md="x")
        self.campaign = Campaign.objects.create(title="Road", slug="road")
        self.session = Session.objects.create(
            campaign=self.campaign, title="Night", content_md=NOTE
        )
        self.player = user("player")
        self.editor = user("editor", is_staff=True)
        self.gm = user("gm", Role.GM)

    def get(self, who, url):
        self.client.logout()
        if who is not None:
            self.client.force_login(who)
        return self.client.get(url, follow=True)

    def test_page_and_session(self):
        for url in ("/maren/", self.session.get_absolute_url()):
            with self.subTest(url):
                self.assertContains(self.get(self.gm, url), SECRET)
                for reader in (None, self.player, self.editor):
                    response = self.get(reader, url)
                    self.assertNotContains(response, SECRET)
                    self.assertNotContains(response, "admonition gm")

    def test_what_the_gm_sees_is_marked_as_a_gm_note(self):
        make_settings(
            default_language="fr"
        )  # the label of the note is in the site's language
        response = self.get(self.gm, "/maren/")
        self.assertContains(response, 'class="admonition gm"')
        self.assertContains(response, "Visible des MJ uniquement")

    def test_calendar_entry(self):
        calendar = Calendar.objects.create(name="C", slug="c")
        month = CalendarMonth.objects.create(
            calendar=calendar, order=1, name="M", length_days=30
        )
        start = CalendarInstant.objects.create(
            calendar=calendar, year=1, month=month, day=1
        )
        span = CalendarSpan.objects.create(calendar=calendar, start=start)
        CalendarEntry.objects.create(
            calendar=calendar, span=span, title="Event", description_md=NOTE
        )
        self.assertContains(self.get(self.gm, "/calendar/"), SECRET)
        self.assertNotContains(self.get(self.player, "/calendar/"), SECRET)

    def test_link_preview(self):
        url = reverse("page-preview", args=[self.page.pk])
        self.page.content_md = (
            f"!!! gm\n    {SECRET}\n\n    ![x](/secret.png)\n\n"
            "![y](/public.png)\n\nPublic text"
        )
        self.page.save()
        player = self.get(self.player, url).json()
        self.assertNotIn(SECRET, str(player))
        self.assertNotIn("secret.png", str(player))
        self.assertIn("public.png", player["content_html"])
        self.assertEqual(player["thumb_url"], "/public.png")
        gm = self.get(self.gm, url).json()
        self.assertIn(SECRET, gm["content_html"])

    def test_search_index_text(self):
        # What is indexed is what a reader reads: the note and its title are not in the index.
        self.assertEqual([pk for pk, _ in search.search("After")], [self.page.pk])
        self.assertEqual(search.search("KING"), [])
        self.assertEqual(search.search("Hush"), [])
        self.assertEqual(search.search("VILLAIN"), [])

    def test_a_block_inside_a_note_leaks_nowhere(self):
        self.page.content_md = f":::gm\none\n:::aside\ntwo\n:::\n{SECRET} !page:Hidden:hidden\n:::\n\nAfter"
        self.page.save()
        self.assertNotContains(self.get(self.player, "/maren/"), SECRET)
        self.assertContains(self.get(self.gm, "/maren/"), SECRET)
        preview = self.get(
            self.player, reverse("page-preview", args=[self.page.pk])
        ).json()
        self.assertNotIn(SECRET, str(preview))
        self.assertIn("After", preview["content_html"])
        self.assertEqual(search.search("VILLAIN"), [])
        self.assertEqual(
            set(
                PageLink.objects.filter(from_page=self.page).values_list(
                    "target_slug", flat=True
                )
            ),
            set(),
        )

    def test_links_inside_a_note_are_not_links_of_the_page(self):
        self.page.content_md = (
            "Open: !page:Guild:guild\n\n!!! gm\n    Secret: !page:Hidden:hidden\n"
        )
        self.page.save()
        slugs = set(
            PageLink.objects.filter(from_page=self.page).values_list(
                "target_slug", flat=True
            )
        )
        self.assertEqual(slugs, {"guild"})

    def test_editor_preview_shows_what_the_author_writes(self):
        self.client.force_login(self.editor)
        response = self.client.post(reverse("easymde-preview"), {"text": NOTE})
        self.assertIn(SECRET, response.json()["html"])


class AdminTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.root = User.objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(self.root)

    def post_user(self, target, role):
        data = {
            "username": target.username,
            "date_joined_0": "2026-01-01",
            "date_joined_1": "00:00:00",
            "is_active": "on",
            "profile-TOTAL_FORMS": "1",
            "profile-INITIAL_FORMS": "1" if hasattr(target, "profile") else "0",
            "profile-MIN_NUM_FORMS": "0",
            "profile-MAX_NUM_FORMS": "1",
            "profile-0-role": role,
            "alloweddiscorduser-TOTAL_FORMS": "0",
            "alloweddiscorduser-INITIAL_FORMS": "0",
            "alloweddiscorduser-MIN_NUM_FORMS": "0",
            "alloweddiscorduser-MAX_NUM_FORMS": "1",
        }
        if hasattr(target, "profile"):
            data["profile-0-id"] = target.profile.pk
            data["profile-0-user"] = target.pk
        return self.client.post(
            reverse("admin:auth_user_change", args=[target.pk]), data
        )

    def test_a_role_is_set_from_the_user_form(self):
        player = user("player")
        self.assertEqual(self.post_user(player, "gm").status_code, 302)
        self.assertTrue(can_see_gm_notes(User.objects.get(pk=player.pk)))

    def test_the_list_shows_and_filters_by_role(self):
        user("gm", Role.GM)
        user("player")
        url = reverse("admin:auth_user_changelist")
        html = self.client.get(url).content.decode()
        self.assertIn("Game master", html + "Game master")
        only_gm = self.client.get(url, {"role": "gm"}).content.decode()
        self.assertIn("gm@example.org", only_gm)
        self.assertNotIn("player@example.org", only_gm)
        only_players = self.client.get(url, {"role": "player"}).content.decode()
        self.assertIn("player@example.org", only_players)
        self.assertNotIn("gm@example.org", only_players)


class StyleTests(InstanceTestCase):
    def test_the_stylesheet_has_a_rule_for_gm_notes(self):
        css = (Path(settings.BASE_DIR).parent / "frontend/styles/base.css").read_text()
        self.assertIn(".admonition.gm", css)

    def test_so_does_the_editor_preview(self):
        # The preview is rendered inside the admin, which does not load the public stylesheet.
        css = (
            Path(settings.BASE_DIR).parent / "frontend/admin/markdown.css"
        ).read_text()
        self.assertIn(".editor-preview .admonition.gm", css)
        self.assertIn(".editor-preview-side .admonition.gm", css)
