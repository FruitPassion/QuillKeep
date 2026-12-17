import tempfile
import time
import zipfile
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.test import override_settings
from PIL import Image

from core.models import MarkdownImage, MarkdownImageUsage
from core.visibility import VIS_PRIVATE, VIS_PUBLIC
from exchange.markdown_import import RENAME, plan_import, run_import
from exchange.sources import ImportProblem, Vault
from pages.models import Page, PageLink, PageRevision, PageSlugAlias, Tag
from setup.tests.utils import InstanceTestCase, make_settings


def png(size=(8, 8)) -> bytes:
    out = BytesIO()
    Image.new("RGB", size, "blue").save(out, format="PNG")
    return out.getvalue()


def vault(**files) -> Vault:
    """``vault(**{"Cities/Port.md": "text"})``: texts are encoded, bytes are kept."""
    return Vault.from_files(
        {
            path: data.encode() if isinstance(data, str) else data
            for path, data in files.items()
        }
    )


class ImportTestCase(InstanceTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        media = tempfile.TemporaryDirectory()
        cls.addClassCleanup(media.cleanup)
        override = override_settings(MEDIA_ROOT=media.name)
        override.enable()
        cls.addClassCleanup(override.disable)

    def setUp(self):
        make_settings()
        self.user = get_user_model().objects.create_user("gm", "g@example.org", "pw")

    def do_import(self, files, **options):
        source = Vault.from_files(files)
        return run_import(source, plan_import(source, **options), self.user)

    def page(self, path: str) -> Page:
        parent = None
        for slug in path.split("/"):
            parent = Page.objects.get(parent=parent, slug=slug)
        return parent


class TreeTests(ImportTestCase):
    def test_folders_and_files_become_pages_in_a_tree(self):
        result = self.do_import(
            {
                "Cities/Port Vael.md": b"A port.",
                "Cities/Old Town/Market.md": b"Stalls.",
                "Readme.md": b"Hello",
                "notes.txt": b"left out",
            }
        )
        self.assertEqual((result.pages, result.folders), (3, 2))
        self.assertEqual(self.page("cities").title, "Cities")
        self.assertEqual(self.page("cities/port-vael").content_md, "A port.")
        market = self.page("cities/old-town/market")
        self.assertEqual(market.get_ancestors().count(), 2)
        self.assertEqual(self.page("readme").parent, None)
        # A folder is a page without a text of its own.
        self.assertEqual(self.page("cities").content_md, "")

    def test_the_tree_stays_sound(self):
        self.do_import(
            {f"F{n % 3}/Sub{n % 2}/Note {n}.md": b"x" for n in range(12)}
            | {"Top.md": b"x"}
        )
        for page in Page.objects.all():
            self.assertEqual(
                page.get_descendant_count(), page.get_descendants().count()
            )
        self.assertEqual(Page.objects.filter(level=2).count(), 12)

    def test_a_note_called_like_its_folder_is_the_text_of_the_folder(self):
        self.do_import(
            {
                "Cities/Cities.md": b"All the cities.",
                "Cities/Port.md": b"x",
                "Rivers.md": b"All the rivers.",
                "Rivers/Long.md": b"x",
            }
        )
        self.assertEqual(self.page("cities").content_md, "All the cities.")
        self.assertEqual(self.page("rivers").content_md, "All the rivers.")
        self.assertEqual(Page.objects.filter(slug="cities").count(), 1)
        self.assertEqual(Page.objects.count(), 4)

    def test_what_is_hidden_or_not_a_note_is_left_out(self):
        source = vault(
            **{
                ".obsidian/app.json": "{}",
                "__MACOSX/x.md": "x",
                "Note.md": "x",
                "script.js": "x",
            }
        )
        plan = plan_import(source)
        self.assertEqual([page.title for page in plan.pages], ["Note"])
        self.assertEqual(plan.ignored, 1)

    def test_pages_are_private_and_published_by_default(self):
        self.do_import({"A.md": b"x"})
        page = Page.objects.get()
        self.assertEqual(page.visibility, VIS_PRIVATE)
        self.assertTrue(page.is_published)

    def test_the_visibility_can_be_chosen(self):
        self.do_import({"A.md": b"x"}, visibility=VIS_PUBLIC)
        self.assertEqual(Page.objects.get().visibility, VIS_PUBLIC)

    def test_a_name_that_makes_no_address_still_makes_a_page(self):
        self.do_import({"日本.md": b"x", "!!!.md": b"x"})
        self.assertEqual(Page.objects.count(), 2)
        self.assertEqual(Page.objects.filter(slug__startswith="page").count(), 2)

    def test_under_a_page_of_the_wiki(self):
        root = Page.objects.create(title="World", slug="world")
        self.do_import({"Cities/Port.md": b"x"}, parent=root)
        self.assertEqual(self.page("world/cities/port").title, "Port")

    def test_each_page_has_a_first_version_in_its_history(self):
        self.do_import({"A.md": b"Text"})
        revision = PageRevision.objects.get()
        self.assertEqual((revision.content_md, revision.author), ("Text", self.user))

    def test_an_empty_vault_changes_nothing(self):
        plan = plan_import(vault())
        result = run_import(vault(), plan, self.user)
        self.assertEqual((result.pages, result.folders), (0, 0))
        self.assertFalse(Page.objects.exists())


class PropertiesTests(ImportTestCase):
    def test_properties_with_aliases_are_left_out_instead_of_unfolded(self):
        # Twelve lists of four times the one before: sixteen million tags once flattened.
        lines = ["a0: &a0 [x]"] + [
            f"a{i}: &a{i} [" + ",".join([f"*a{i - 1}"] * 4) + "]" for i in range(1, 12)
        ]
        note = "---\n" + "\n".join(lines) + "\ntags: *a11\n---\nText.\n"
        started = time.monotonic()
        plan = plan_import(Vault.from_files({"Note.md": note.encode()}))
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual(plan.pages[0].tags, [])
        self.assertEqual(plan.pages[0].body, "Text.\n")
        self.assertTrue(any("could not be read" in text for text in plan.warnings))

    def test_title_type_tags_and_aliases(self):
        self.do_import(
            {
                "Drakor.md": (
                    b"---\n"
                    b"title: Drakor the Black\n"
                    b"type: Character\n"
                    b"tags: [villain, '#north']\n"
                    b"aliases:\n  - The Black King\n  - Dark Lord\n"
                    b"cssclass: wide\n"
                    b"---\n"
                    b"He rules.\n"
                )
            }
        )
        page = Page.objects.get()
        self.assertEqual(page.title, "Drakor the Black")
        self.assertEqual(page.type, Page.TYPE_PERSON)
        self.assertEqual(page.content_md, "He rules.\n")
        self.assertEqual(
            sorted(page.tags.values_list("name", flat=True)), ["north", "villain"]
        )
        # The name of the file keeps working in links, with the aliases.
        self.assertEqual(
            sorted(PageSlugAlias.objects.values_list("slug", flat=True)),
            ["dark-lord", "drakor", "the-black-king"],
        )

    def test_tags_may_be_a_text_and_exist_once(self):
        Tag.objects.create(name="Villain", slug="villain")
        self.do_import(
            {
                "A.md": b"---\ntags: villain, North\n---\nx",
                "B.md": b"---\ntags:\n  - north\n---\nx",
            }
        )
        self.assertEqual(
            sorted(Tag.objects.values_list("name", flat=True)), ["North", "Villain"]
        )
        self.assertEqual(Tag.objects.get(name="North").pages.count(), 2)

    def test_an_unknown_type_is_said(self):
        plan = plan_import(vault(**{"A.md": "---\ntype: gadget\n---\nx"}))
        self.assertIn("gadget", plan.warnings[0])
        self.assertEqual(plan.pages[0].type, Page.TYPE_GENERIC)

    def test_properties_that_cannot_be_read_are_dropped_and_said(self):
        self.do_import({"A.md": b"---\nkey: [unclosed\n---\nBody"})
        self.assertEqual(Page.objects.get().content_md, "Body")
        plan = plan_import(vault(**{"A.md": "---\nkey: [unclosed\n---\nBody"}))
        self.assertEqual(len(plan.warnings), 1)

    def test_a_text_with_a_rule_is_not_taken_for_properties(self):
        self.do_import({"A.md": b"Before\n\n---\n\nAfter"})
        self.assertEqual(Page.objects.get().content_md, "Before\n\n---\n\nAfter")

    def test_other_encodings_and_line_ends(self):
        self.do_import({"A.md": "Café\r\nlight".encode("cp1252")})
        self.assertEqual(Page.objects.get().content_md, "Café\nlight")


class LinkTests(ImportTestCase):
    def test_wiki_links_are_kept_and_lead_to_the_pages(self):
        self.do_import(
            {
                "Port Vael.md": b"See [[Drakor]] and [[the black king|him]].",
                "Drakor.md": b"---\naliases: [The Black King]\n---\nRules [[Port Vael#History]].",
            }
        )
        port = Page.objects.get(title="Port Vael")
        self.assertEqual(
            sorted(
                PageLink.objects.filter(from_page=port).values_list(
                    "to_page__title", flat=True
                )
            ),
            ["Drakor", "Drakor"],
        )
        self.assertIn("[[Drakor]]", port.content_md)

    def test_links_that_lead_nowhere_are_counted(self):
        source = vault(
            **{"A.md": "[[Nobody]] [[Nobody|again]] [[B]] `[[In code]]`", "B.md": "x"}
        )
        plan = plan_import(source)
        self.assertEqual(dict(plan.unresolved), {"Nobody": 2})
        result = run_import(source, plan, self.user)
        self.assertEqual(dict(result.unresolved), {"Nobody": 2})

    def test_a_link_to_a_page_that_is_already_in_the_wiki_is_fine(self):
        Page.objects.create(title="Drakor", slug="drakor", type="person")
        plan = plan_import(vault(**{"A.md": "[[Drakor]] [[drakor]]"}))
        self.assertEqual(plan.unresolved, {})

    def test_markdown_links_between_notes_become_wiki_links(self):
        self.do_import(
            {
                "Cities/Port.md": b"[Back](../Index.md), [the keep](Keep.md#Walls) "
                b"[Keep](Keep.md) [out](https://example.org/a.md) [top](#top)",
                "Cities/Keep.md": b"x",
                "Index.md": b"x",
            }
        )
        text = Page.objects.get(title="Port").content_md
        self.assertEqual(
            text,
            "[[Index|Back]], [[Keep#Walls|the keep]] [[Keep]] "
            "[out](https://example.org/a.md) [top](#top)",
        )

    def test_when_a_title_is_used_twice_the_link_gives_the_address(self):
        self.do_import(
            {
                "A/Keep.md": b"x",
                "B/Keep.md": b"x",
                "Index.md": b"[one](A/Keep.md) [two](B/Keep.md)",
            }
        )
        index = Page.objects.get(title="Index")
        self.assertEqual(index.content_md, "[[/a/keep|one]] [[/b/keep|two]]")
        self.assertEqual(
            sorted(
                index.outgoing_links.values_list("to_page__parent__slug", flat=True)
            ),
            ["a", "b"],
        )

    def test_code_is_left_alone(self):
        self.do_import(
            {
                "A.md": b"`[x](B.md)`\n\n```\n[x](B.md) ![[p.png]]\n```\n\n[x](B.md)",
                "B.md": b"x",
                "p.png": png(),
            }
        )
        self.assertEqual(
            Page.objects.get(title="A").content_md,
            "`[x](B.md)`\n\n```\n[x](B.md) ![[p.png]]\n```\n\n[[B|x]]",
        )

    def test_an_embedded_note_is_kept_and_said(self):
        plan = plan_import(vault(**{"A.md": "![[Other note]]", "Other note.md": "x"}))
        self.assertIn("Other note", " ".join(plan.warnings))


class ImageTests(ImportTestCase):
    def test_images_are_stored_like_those_of_the_editor(self):
        self.do_import(
            {
                "Port.md": b"![[harbor.png|200]]\n\n![[harbor.png]]\n\n![The map](img/map.png)",
                "Pictures/harbor.png": png(),
                "img/map.png": png((16, 16)),
                "img/unused.png": png(),
            }
        )
        self.assertEqual(MarkdownImage.objects.count(), 2)
        image = MarkdownImage.objects.filter(uploaded_by=self.user).first()
        self.assertTrue(image.file.name.endswith(".webp"))
        with default_storage.open(image.file.name) as stored:
            self.assertEqual(Image.open(stored).format, "WEBP")
        text = Page.objects.get(title="Port").content_md
        urls = [part.split("(")[1].split(")")[0] for part in text.split("\n\n")]
        self.assertTrue(all(url.startswith("/media/markdown_images/") for url in urls))
        self.assertEqual(urls[0], urls[1])  # the same file is stored once
        self.assertTrue(text.startswith("![harbor](/media/"))
        self.assertIn('{: width="200" }', text)
        self.assertIn("![The map](/media/", text)
        # The wiki knows which page shows which image (to find the unused ones).
        self.assertEqual(
            MarkdownImageUsage.objects.filter(content_type__model="page").count(), 2
        )

    def test_an_image_next_to_the_note_wins_over_one_elsewhere(self):
        self.do_import(
            {
                "A/Note.md": b"![[pic.png]]",
                "A/pic.png": png((10, 10)),
                "B/pic.png": png((20, 20)),
            }
        )
        self.assertEqual(MarkdownImage.objects.count(), 1)
        with MarkdownImage.objects.get().file.open() as stored:
            self.assertEqual(Image.open(stored).size, (10, 10))

    def test_a_missing_image_is_said_and_the_text_is_kept(self):
        source = vault(
            **{"A.md": "![[gone.png]] ![](nope.png) ![ext](https://x.org/a.png)"}
        )
        plan = plan_import(source)
        self.assertEqual(len(plan.warnings), 2)
        run_import(source, plan, self.user)
        self.assertEqual(
            Page.objects.get().content_md,
            "![[gone.png]] ![](nope.png) ![ext](https://x.org/a.png)",
        )

    def test_a_file_that_is_not_an_image_is_said_and_the_import_goes_on(self):
        result = self.do_import({"A.md": b"![[fake.png]]", "fake.png": b"not an image"})
        self.assertEqual(result.images, 0)
        self.assertIn("fake.png", " ".join(result.warnings))
        self.assertEqual(Page.objects.count(), 1)

    def test_images_of_a_page_that_is_not_imported_are_not_either(self):
        Page.objects.create(title="A", slug="a")
        result = self.do_import({"A.md": b"![[p.png]]", "p.png": png()})
        self.assertEqual((result.pages, result.images), (0, 0))
        self.assertFalse(MarkdownImage.objects.exists())


class ConflictTests(ImportTestCase):
    def test_a_page_that_exists_is_skipped_by_default(self):
        old = Page.objects.create(title="Port", slug="port", content_md="Mine")
        source = vault(**{"Port.md": "Theirs", "Keep.md": "x"})
        plan = plan_import(source)
        self.assertEqual(
            [(c.title, c.skipped) for c in plan.conflicts], [("Port", True)]
        )
        result = run_import(source, plan, self.user)
        self.assertEqual(result.pages, 1)
        old.refresh_from_db()
        self.assertEqual(old.content_md, "Mine")

    def test_or_kept_next_to_the_other_under_another_address(self):
        Page.objects.create(title="Port", slug="port", content_md="Mine")
        self.do_import({"Port.md": b"Theirs"}, on_conflict=RENAME)
        self.assertEqual(Page.objects.get(slug="port-2").content_md, "Theirs")

    def test_a_folder_that_exists_receives_the_pages(self):
        cities = Page.objects.create(title="Cities", slug="cities")
        source = vault(**{"Cities/Port.md": "x", "Cities/Cities.md": "Their text"})
        plan = plan_import(source)
        self.assertEqual(
            (plan.new_folders, plan.reused_folders, plan.new_pages), (0, 1, 1)
        )
        run_import(source, plan, self.user)
        self.assertEqual(Page.objects.filter(slug="cities").count(), 1)
        self.assertEqual(Page.objects.get(slug="port").parent, cities)
        cities.refresh_from_db()
        self.assertEqual(cities.content_md, "")

    def test_two_files_with_the_same_address_both_come(self):
        self.do_import({"Café.md": b"1", "Cafe.md": b"2"})
        self.assertEqual(
            sorted(Page.objects.values_list("slug", flat=True)), ["cafe", "cafe-2"]
        )

    def test_a_name_taken_by_the_site_itself_is_changed(self):
        self.do_import({"Maps/Atlas.md": b"x", "Admin.md": b"x"})
        self.assertEqual(
            sorted(Page.objects.filter(parent=None).values_list("slug", flat=True)),
            ["admin-2", "maps-2"],
        )

    def test_the_same_names_under_a_page_are_fine(self):
        root = Page.objects.create(title="World", slug="world")
        self.do_import({"Maps/Atlas.md": b"x"}, parent=root)
        self.assertTrue(Page.objects.filter(slug="maps", parent=root).exists())

    def test_the_new_pages_inherit_the_group_of_navigation_of_their_parent(self):
        from pages.models import NavGroup

        group = NavGroup.objects.create(name="Lore")
        root = Page.objects.create(title="World", slug="world", nav_group=group)
        self.do_import({"Cities/Port.md": b"x"}, parent=root)
        self.assertEqual(self.page("world/cities/port").nav_group, group)


class PreviewTests(ImportTestCase):
    def test_the_plan_changes_nothing(self):
        source = vault(
            **{"A/B.md": "![[p.png]] [[Nobody]]", "p.png": png(), "C.md": "x"}
        )
        plan = plan_import(source)
        self.assertEqual(
            (plan.new_pages, plan.new_folders, len(plan.images)), (2, 1, 1)
        )
        self.assertEqual(dict(plan.unresolved), {"Nobody": 1})
        self.assertFalse(Page.objects.exists())
        self.assertFalse(MarkdownImage.objects.exists())
        self.assertFalse(Tag.objects.exists())

    def test_it_says_what_would_be_made_under_which_address(self):
        plan = plan_import(vault(**{"Cities/Port Vael.md": "x"}))
        self.assertEqual(
            [(p.title, p.path) for p in plan.pages],
            [("Cities", "cities"), ("Port Vael", "cities/port-vael")],
        )


class AllOrNothingTests(ImportTestCase):
    def test_a_failure_leaves_neither_pages_nor_files(self):
        source = vault(**{"A.md": "![[p.png]]", "B.md": "x", "p.png": png()})
        plan = plan_import(source)
        original = Page.objects.create
        calls = []

        def create(**fields):
            calls.append(fields["title"])
            if len(calls) == 2:
                raise RuntimeError("boom")
            return original(**fields)

        with mock.patch.object(Page.objects, "create", side_effect=create):
            with self.assertRaises(RuntimeError):
                run_import(source, plan, self.user)
        self.assertFalse(Page.objects.exists())
        self.assertFalse(MarkdownImage.objects.exists())
        self.assertEqual(default_storage.listdir("markdown_images")[1], [])


class ArchiveTests(InstanceTestCase):
    @staticmethod
    def archive(entries: dict[str, bytes]) -> BytesIO:
        out = BytesIO()
        with zipfile.ZipFile(out, "w") as zipped:
            for name, data in entries.items():
                zipped.writestr(name, data)
        out.seek(0)
        return out

    def test_a_folder_zipped_with_its_own_name_starts_inside_it(self):
        source = Vault.from_zip(
            self.archive({"My vault/A.md": b"x", "My vault/Sub/B.md": b"x"})
        )
        self.assertEqual(source.paths, ["A.md", "Sub/B.md"])

    def test_the_contents_of_a_folder_zipped_stay_as_they_are(self):
        source = Vault.from_zip(self.archive({"A.md": b"x", "Sub/B.md": b"x"}))
        self.assertEqual(source.paths, ["A.md", "Sub/B.md"])

    def test_a_vault_with_one_folder_only_keeps_it_if_there_are_files_beside(self):
        source = Vault.from_zip(self.archive({"Sub/B.md": b"x", "A.md": b"x"}))
        self.assertEqual(source.paths, ["A.md", "Sub/B.md"])

    def test_nothing_leaves_the_folder(self):
        source = Vault.from_zip(
            self.archive(
                {
                    "../evil.md": b"x",
                    "/abs.md": b"x",
                    "a/../../up.md": b"x",
                    ".git/config": b"x",
                    ".obsidian/app.json": b"x",
                    "__MACOSX/._A.md": b"x",
                    "ok.md": b"x",
                }
            )
        )
        self.assertEqual(source.paths, ["ok.md"])

    def test_what_is_not_an_archive_is_refused(self):
        with self.assertRaises(ImportProblem):
            Vault.from_zip(BytesIO(b"plain text"))

    def test_an_archive_that_would_be_huge_is_refused(self):
        with mock.patch("exchange.sources.MAX_UNPACKED_BYTES", 5):
            with self.assertRaises(ImportProblem):
                Vault.from_zip(self.archive({"A.md": b"123456"}))

    def test_a_note_that_is_too_large_is_left_out_and_said(self):
        with mock.patch("exchange.markdown_import.MAX_NOTE_BYTES", 3):
            plan = plan_import(vault(**{"A.md": "1234", "B.md": "12"}))
        self.assertEqual([page.title for page in plan.pages], ["B"])
        self.assertEqual(len(plan.warnings), 1)

    def test_a_folder_on_disk_is_read_without_following_links(self):
        with (
            tempfile.TemporaryDirectory() as outside,
            tempfile.TemporaryDirectory() as inside,
        ):
            from pathlib import Path

            Path(outside, "secret.md").write_text("secret")
            Path(inside, "A.md").write_text("a")
            Path(inside, "Sub").mkdir()
            Path(inside, "Sub", "B.md").write_text("b")
            Path(inside, ".obsidian").mkdir()
            Path(inside, ".obsidian", "x.md").write_text("x")
            Path(inside, "link.md").symlink_to(Path(outside, "secret.md"))
            source = Vault.from_folder(inside)
        self.assertEqual(source.paths, ["A.md", "Sub/B.md"])

    def test_a_path_that_is_no_folder_is_refused(self):
        with self.assertRaises(ImportProblem):
            Vault.from_folder("/does/not/exist")


class ReviewFixesTests(ImportTestCase):
    def test_a_link_written_before_the_alias_it_uses_is_made_still_leads_there(self):
        # "A" is made before "Z": its link used a name that only an alias of "Z" gives.
        result = self.do_import(
            {
                "A.md": b"See [[The Black King]].",
                "Z.md": b"---\naliases: [The Black King]\n---\nHe rules.",
            }
        )
        link = PageLink.objects.get(from_page__title="A")
        self.assertEqual(link.to_page, Page.objects.get(title="Z"))
        self.assertEqual(dict(result.unresolved), {})

    def test_an_alias_without_a_letter_makes_no_address(self):
        source = vault(**{"A.md": "---\naliases: [日本]\n---\nx", "B.md": "[[日本]]"})
        plan = plan_import(source)
        self.assertEqual(dict(plan.unresolved), {"日本": 1})
        run_import(source, plan, self.user)
        self.assertFalse(PageSlugAlias.objects.exists())

    def test_a_rule_at_the_top_is_not_taken_for_properties(self):
        text = "---\nAn intro\n---\nThe rest"
        self.do_import({"A.md": text.encode()})
        self.assertEqual(Page.objects.get().content_md, text)
        self.assertEqual(plan_import(vault(**{"A.md": text})).warnings, [])

    def test_an_image_larger_than_allowed_is_not_read(self):
        source = vault(**{"A.md": "![[p.png]]", "p.png": png()})
        plan = plan_import(source)
        read, original = [], Vault.read

        def spy(self, path):
            read.append(path)
            return original(self, path)

        with (
            mock.patch("exchange.markdown_import.MAX_IMAGE_BYTES", 10),
            mock.patch.object(Vault, "read", spy),
        ):
            result = run_import(source, plan, self.user)
        self.assertNotIn("p.png", read)
        self.assertEqual(result.images, 0)
        self.assertIn("too large", " ".join(result.warnings))
        self.assertEqual(Page.objects.count(), 1)

    def test_names_written_with_an_accent_and_a_letter_find_each_other(self):
        decomposed = "Cafe\u0301"
        self.do_import(
            {
                f"{decomposed}.md": f"![[{decomposed}.png]] [[Café]]".encode(),
                f"{decomposed}.png": png(),
            }
        )
        page = Page.objects.get()
        self.assertEqual(page.title, "Café")
        self.assertIn("/media/markdown_images/", page.content_md)

    def test_the_items_of_a_list_of_tags_are_kept_whole(self):
        self.do_import({"A.md": b'---\ntags: [north pole, "#capital"]\n---\nx'})
        self.assertEqual(
            sorted(Tag.objects.values_list("name", flat=True)),
            ["capital", "north pole"],
        )

    def test_properties_that_are_too_long_are_not_read(self):
        block = "\n".join(f"key{n}: value" for n in range(5000))
        source = vault(**{"A.md": f"---\n{block}\n---\nBody"})
        plan = plan_import(source)
        self.assertEqual(len(plan.warnings), 1)
        self.assertEqual(plan.pages[0].body, "Body")
