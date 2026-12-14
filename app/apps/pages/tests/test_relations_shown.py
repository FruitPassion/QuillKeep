"""Relations under a page: one list, each worded from the side of the page being read."""

from django.utils.html import strip_tags

from core.visibility import VIS_PRIVATE
from pages.models import Page, Relation
from setup.tests.utils import InstanceTestCase, make_settings


def make(title, content="Text.", **fields):
    return Page.objects.create(
        title=title, slug=title.lower(), content_md=content, **fields
    )


class RelationListTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.baron = make("Baron")

    def lines(self, page):
        html = self.client.get(page.get_absolute_url()).content.decode()
        start = html.find('<section class="page-meta__block relations"')
        if start < 0:
            return []
        section = html[start : html.index("</section>", start)]
        return [
            " ".join(strip_tags(item.split("</li>")[0].split(">", 1)[1]).split())
            for item in section.split("<li")[1:]
        ]

    def test_each_side_reads_its_own_way(self):
        cases = [
            (Relation.Type.MEMBER, "Member of", "Member"),
            (Relation.Type.PARENT, "Parent", "Child"),
            (Relation.Type.CHILD, "Child", "Parent"),
            (Relation.Type.BELONGS, "Belongs to", "Includes"),
            (Relation.Type.ENEMY, "Enemy", "Enemy"),
        ]
        other = make("Guild")
        for kind, from_source, from_target in cases:
            with self.subTest(kind=kind):
                Relation.objects.all().delete()
                Relation.objects.create(source=self.baron, target=other, type=kind)
                self.assertEqual(self.lines(self.baron), [f"{from_source} : Guild"])
                self.assertEqual(self.lines(other), [f"{from_target} : Baron"])

    def test_one_list_with_the_descriptions(self):
        Relation.objects.create(
            source=self.baron,
            target=make("Zed"),
            type=Relation.Type.ALLY,
            description="Old friends.",
        )
        Relation.objects.create(
            source=make("Abel"), target=self.baron, type=Relation.Type.ENEMY
        )
        self.assertEqual(
            self.lines(self.baron),
            ["Ally : Zed — Old friends.", "Enemy : Abel"],
        )

    def test_a_page_the_reader_may_not_see_is_left_out(self):
        Relation.objects.create(
            source=self.baron,
            target=make("God", visibility=VIS_PRIVATE),
            type=Relation.Type.ALLY,
        )
        self.assertEqual(self.lines(self.baron), [])

    def test_a_folder_shows_them_too(self):
        folder = make("Nobles", content="")
        Relation.objects.create(
            source=folder, target=self.baron, type=Relation.Type.RELATED
        )
        self.assertEqual(self.lines(folder), ["Related to : Baron"])
