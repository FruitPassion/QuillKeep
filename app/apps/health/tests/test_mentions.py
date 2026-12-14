from unittest.mock import patch

from django.utils import timezone

from campaigns.models import Campaign, Session
from health.mentions import citing, count_for, unlinked_mentions
from health.models import IgnoredTitle
from pages.models import Page, PageSlugAlias
from pages.utils import links_in
from setup.tests.utils import InstanceTestCase, make_settings


def make(title, slug, parent=None, content="", **fields):
    return Page.objects.create(
        title=title, slug=slug, parent=parent, content_md=content, **fields
    )


def apply(text, mentions):
    """What the editor does with the buttons: one link per page, from the last one."""
    first = {}
    for mention in mentions:
        first.setdefault(mention.page_id, mention)
    for mention in sorted(first.values(), key=lambda m: -m.start):
        text = text[: mention.start] + mention.replacement + text[mention.end :]
    return text


class DetectionTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.drakor = make("Drakor", "drakor")

    def written(self, text, source=None):
        return [m.written for m in unlinked_mentions(text, source)]

    def test_plain_text(self):
        self.assertEqual(
            self.written("We met Drakor at dawn. DRAKOR's men."),
            ["Drakor", "DRAKOR"],
        )

    def test_accents_are_ignored(self):
        make("Épée d'Aurore", "epee-daurore")
        self.assertEqual(self.written("Une epee d’aurore brille."), ["epee d’aurore"])

    def test_whole_words(self):
        self.assertEqual(self.written("Drakoria and Undrakor, Anti-Drakor."), [])

    def test_not_over_two_lines_or_a_sentence(self):
        make("Port Royal", "port-royal")
        self.assertEqual(self.written("Port. Royal\nPort\nRoyal"), [])

    def test_short_titles(self):
        make("Or", "or")
        make("Est", "est")
        self.assertEqual(self.written("Or, c'est à l'est."), [])

    def test_longest_name_wins(self):
        make("Port", "port")
        make("Royal", "royal")
        port_royal = make("Port Royal", "port-royal")
        found = unlinked_mentions("Sail to Port Royal.")
        self.assertEqual(
            [(m.written, m.page_id) for m in found], [("Port Royal", port_royal.pk)]
        )
        IgnoredTitle.objects.create(page=port_royal)
        self.assertEqual(self.written("Sail to Port Royal."), [])

    def test_outside_prose(self):
        texts = [
            "[[Other|Drakor]]",
            "![[Drakor.png]]",
            "[Drakor](https://example.org/)",
            "[the man](https://example.org/Drakor)",
            "![Drakor](/media/x.webp){: .img-left title=Drakor }",
            "A `Drakor` in code",
            "```\nDrakor\n```",
            "    Drakor in an indented block",
            "## About Drakor",
            "About Drakor\n============",
            ":::gm Secret\nDrakor lies.\n:::",
            '!!! gm "Secret"\n    Drakor lies.',
            "!!! note Drakor\n    Text.",
            "See https://example.org/Drakor now",
            "Write to drakor@example.org",
            "!page:Drakor:drakor",
            "<div>\nDrakor\n</div>",
            '<span title="Drakor">x</span>',
            "<!-- Drakor -->",
            "A note[^Drakor].\n\n[^Drakor]: Nothing.",
            "[Drakor]\n\n[Drakor]: https://example.org/",
        ]
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(self.written(text), [])

    def test_formatting_and_lists_are_prose(self):
        texts = [
            "**Drakor** rules",
            "_Drakor_",
            "- Drakor",
            "> Drakor",
            "!!! note\n    Drakor is here.",
        ]
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(self.written(text), ["Drakor"])

    def test_already_linked_pages_are_left_out(self):
        other = make("Vael", "vael")
        found = unlinked_mentions("[[Drakor]] then Drakor and Vael")
        self.assertEqual([m.page_id for m in found], [other.pk])

    def test_not_itself(self):
        self.assertEqual(self.written("Drakor is old.", self.drakor.pk), [])

    def test_former_address(self):
        PageSlugAlias.objects.create(page=self.drakor, slug="the-black-king")
        for text in ("All hail The Black King.", "All hail the black-king."):
            with self.subTest(text=text):
                found = unlinked_mentions(text)
                self.assertEqual([m.page_id for m in found], [self.drakor.pk])

    def test_replacement_leads_to_the_page(self):
        PageSlugAlias.objects.create(page=self.drakor, slug="black-king")
        epee = make("Épée", "epee")
        for text, page in (
            ("drakor came", self.drakor),
            ("The black king came", self.drakor),
            ("an epee", epee),
        ):
            with self.subTest(text=text):
                linked = apply(text, unlinked_mentions(text))
                self.assertEqual([pk for pk, *_ in links_in(linked)], [page.pk])
                self.assertEqual(unlinked_mentions(linked), [])
        self.assertEqual(
            apply("drakor came", unlinked_mentions("drakor came")),
            "[[drakor]] came",
        )

    def test_shared_title(self):
        north = make("North", "north")
        south = make("South", "south")
        make("Épée", "blade", parent=north)
        here = make("Armoury", "armoury", parent=south)
        near = make("Épée", "sword", parent=south)
        # The name as written leads nowhere: the link names the place, and keeps the text.
        (found,) = unlinked_mentions("Take the epee.", here.pk)
        self.assertEqual(found.replacement, "[[/south/sword|epee]]")
        self.assertEqual(
            [pk for pk, *_ in links_in(found.replacement, here.pk)], [near.pk]
        )
        # Written as the title, the closest page is the one it already leads to.
        (found,) = unlinked_mentions("Take the Épée.", here.pk)
        self.assertEqual((found.page_id, found.replacement), (near.pk, "[[Épée]]"))

    def test_in_a_table(self):
        sword = make("Épée", "blade")
        text = "| What |\n| --- |\n| epee |"
        (found,) = unlinked_mentions(text)
        # The bar must not end the cell.
        self.assertEqual(found.replacement, r"[[Épée\|epee]]")
        self.assertEqual([pk for pk, *_ in links_in(apply(text, [found]))], [sword.pk])

    def test_position_as_the_editor_counts(self):
        (mention,) = unlinked_mentions("First line\n🐉🐉 Drakor")
        self.assertEqual((mention.line, mention.ch, mention.length), (1, 5, 6))
        self.assertEqual((mention.before, mention.after), ("🐉🐉 ", ""))

    def test_count_is_kept(self):
        page = make("Road", "road", content="Drakor, Drakor")
        self.assertEqual(count_for(page, page.content_md), 1)
        with patch("health.mentions.unlinked_mentions") as search:
            self.assertEqual(count_for(page, page.content_md), 1)
        search.assert_not_called()
        IgnoredTitle.objects.create(page=self.drakor)
        self.assertEqual(count_for(page, page.content_md), 0)


class CitingTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.drakor = make("Drakor", "drakor", content="I am Drakor.")

    def test_pages_and_sessions(self):
        campaign = Campaign.objects.create(title="Road", slug="road")
        session = Session.objects.create(
            campaign=campaign,
            title="One",
            content_md="Drakor appears.",
            date=timezone.now().date(),
        )
        Session.objects.create(
            campaign=campaign, title="Two", content_md="[[Drakor]] leaves."
        )
        indexed = make("Vael", "vael", content="Vael fears drakor.")
        hidden = make("Draft", "draft", content="Drakor?", is_published=False)
        make("Linked", "linked", content="[[Drakor]] and Drakor")
        make("Secret", "secret", content=":::gm\nDrakor\n:::")
        make("Other", "other", content="Nothing.")

        pages, sessions = citing(self.drakor, Session.objects.all())
        self.assertEqual(pages, [hidden, indexed])
        self.assertEqual(sessions, [session])
        self.assertEqual(citing(self.drakor)[1], [])

    def test_former_address_and_ignored(self):
        PageSlugAlias.objects.create(page=self.drakor, slug="black-king")
        page = make("Vael", "vael", content="The Black King sleeps.")
        self.assertEqual(citing(self.drakor)[0], [page])
        IgnoredTitle.objects.create(page=self.drakor)
        self.assertEqual(citing(self.drakor), ([], []))
