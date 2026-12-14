from django.contrib.auth.models import Group, Permission, User
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core.visibility import VIS_GROUPS, VIS_PRIVATE
from multilingual.services import store
from network import graph
from pages.models import Page, Relation, Tag
from setup.models import InstanceSettings
from setup.tests.utils import InstanceTestCase, MultilingualTestCase, make_settings
from timeline.models import (
    Calendar,
    CalendarEntry,
    CalendarInstant,
    CalendarMonth,
    CalendarSpan,
    Era,
)


def page(title, content="Text", **fields):
    fields.setdefault("slug", title.lower().replace(" ", "-"))
    return Page.objects.create(title=title, content_md=content, **fields)


class GraphTestCase(InstanceTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        make_settings()

    def data(self, **params):
        response = self.client.get(reverse("graph-data"), params)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def titles(self, data):
        return {node["title"] for node in data["nodes"]}

    def edges(self, data):
        names = {node["id"]: node["title"] for node in data["nodes"]}
        return {
            (names[edge["source"]], names[edge["target"]], edge["kind"])
            for edge in data["edges"]
        }


class NamingTests(GraphTestCase):
    def test_relations_and_families_are_named_for_the_lines(self):
        data = self.data()
        self.assertEqual(data["relations"]["member"], "Member")
        self.assertEqual(data["families"]["alliance"], "Alliances")

    def test_pages_of_the_same_title_are_told_apart_by_their_parent(self):
        town = page("Town")
        city = page("City")
        page("Port", slug="port-town", parent=town)
        page("Port", slug="port-city", parent=city)
        contexts = {
            (node["title"], node.get("context")) for node in self.data()["nodes"]
        }
        self.assertEqual(
            contexts,
            {("Town", None), ("City", None), ("Port", "Town"), ("Port", "City")},
        )

    def test_a_hidden_page_of_the_same_title_does_not_show_in_the_names(self):
        secret = page("Secret", visibility=VIS_PRIVATE)
        page("Port", slug="port-secret", parent=secret)
        page("Port", slug="port-open")
        self.assertEqual(
            [(node["title"], node.get("context")) for node in self.data()["nodes"]],
            [("Port", None)],
        )
        self.client.force_login(User.objects.create_user("gm", is_staff=True))
        self.assertIn("Secret", [node.get("context") for node in self.data()["nodes"]])


class VisibilityTests(GraphTestCase):
    def setUp(self):
        super().setUp()
        self.players = Group.objects.create(name="Players")
        self.town = page(
            "Town",
            "[[Secret]], [[Guild]] and [[Draft]].\n\n:::gm\n[[Whisper]] [[Hidden Name]]\n:::\n",
        )
        self.secret = page(
            "Secret", "[[Town]] and [[Only Secret]].", visibility=VIS_PRIVATE
        )
        self.guild = page("Guild", "[[Town]]", visibility=VIS_GROUPS)
        self.guild.allowed_groups.add(self.players)
        self.draft = page("Draft", "[[Town]] [[Only Draft]]", is_published=False)
        page("Below draft", "[[Town]]", parent=self.draft)
        page("Whisper")
        Relation.objects.create(source=self.town, target=self.secret, type="enemy")

    def test_a_visitor_gets_nothing_of_what_she_may_not_read(self):
        data = self.data()
        self.assertEqual(self.titles(data), {"Town", "Whisper"})
        self.assertEqual(data["edges"], [])

    def test_a_player_gets_the_pages_of_her_group(self):
        user = User.objects.create_user("player")
        user.groups.add(self.players)
        self.client.force_login(user)
        data = self.data()
        self.assertEqual(self.titles(data), {"Town", "Whisper", "Guild"})
        self.assertEqual(
            self.edges(data), {("Town", "Guild", "link"), ("Guild", "Town", "link")}
        )

    def test_the_staff_get_every_published_page_but_no_gm_note_link(self):
        self.client.force_login(User.objects.create_user("gm", is_staff=True))
        data = self.data()
        self.assertEqual(
            self.titles(data), {"Town", "Whisper", "Guild", "Secret", "Only Secret"}
        )
        self.assertIn(("Town", "Secret", "enemy"), self.edges(data))
        self.assertNotIn(("Town", "Whisper", "link"), self.edges(data))

    def test_the_local_graph_of_a_hidden_page_does_not_exist(self):
        for pk in (self.secret.pk, self.draft.pk, 999999):
            response = self.client.get(reverse("graph-data"), {"around": pk})
            self.assertEqual(response.status_code, 404, pk)


class GhostTests(GraphTestCase):
    def setUp(self):
        super().setUp()
        self.town = page("Town", "[[Captain Rook]] waits.")
        page("Secret", "[[captain rook]] is a spy.", visibility=VIS_PRIVATE)

    def test_an_unwritten_page_is_a_node_named_as_the_reader_sees_it(self):
        data = self.data()
        ghost = next(node for node in data["nodes"] if node.get("ghost"))
        self.assertEqual((ghost["title"], ghost["url"]), ("Captain Rook", ""))
        self.assertEqual(self.edges(data), {("Town", "Captain Rook", "link")})

    def test_who_may_add_pages_gets_the_form(self):
        user = User.objects.create_user("gm", is_staff=True)
        user.user_permissions.add(Permission.objects.get(codename="add_page"))
        self.client.force_login(user)
        ghost = next(node for node in self.data()["nodes"] if node.get("ghost"))
        self.assertIn(reverse("admin:pages_page_add"), ghost["url"])
        self.assertIn("slug=captain-rook", ghost["url"])


class ContentTests(GraphTestCase):
    def setUp(self):
        super().setUp()
        self.a = page("A", "[[B]]")
        self.b = page("B", "[[C]]", parent=self.a)
        self.c = page("C", "[[D]]")
        self.d = page("D")

    def test_the_local_graph_stops_at_one_or_two_steps(self):
        self.assertEqual(self.titles(self.data(around=self.a.pk)), {"A", "B"})
        data = self.data(around=self.a.pk, depth=2)
        self.assertEqual(self.titles(data), {"A", "B", "C"})
        self.assertEqual((data["center"], data["truncated"]), (str(self.a.pk), False))

    def test_a_crowded_neighbourhood_is_cut_and_said_so(self):
        previous, graph.MAX_LOCAL_NODES = graph.MAX_LOCAL_NODES, 2
        self.addCleanup(setattr, graph, "MAX_LOCAL_NODES", previous)
        data = self.data(around=self.b.pk)
        self.assertEqual((len(data["nodes"]), data["truncated"]), (2, True))

    def test_types_folders_and_tags(self):
        tag = Tag.objects.create(name="People")
        self.data()  # cached before the tag is put
        self.a.tags.add(tag)
        data = self.data()
        node = next(n for n in data["nodes"] if n["title"] == "A")
        self.assertEqual(node["tags"], [str(tag.pk)])
        self.assertEqual(data["tags"], {str(tag.pk): "People"})
        self.assertEqual(data["folders"], {str(self.a.pk): "A"})
        self.assertIn("person", data["types"])

    def test_a_new_link_or_relation_shows_at_once(self):
        self.data()
        self.d.content_md = "[[A]]"
        self.d.save()
        self.assertIn(("D", "A", "link"), self.edges(self.data()))
        relation = Relation.objects.create(source=self.a, target=self.d, type="ally")
        self.assertIn(("A", "D", "ally"), self.edges(self.data()))
        relation.delete()
        self.assertNotIn(("A", "D", "ally"), self.edges(self.data()))

    def test_the_number_of_queries_does_not_grow_with_the_wiki(self):
        def count():
            cache.clear()
            graph._local = (None, None)
            with CaptureQueriesContext(connection) as queries:
                self.data()
            return len(queries)

        few = count()
        for number in range(30):
            page(f"More {number}", f"[[A]] [[Missing {number}]]")
        self.assertEqual(count(), few)


class PeriodTests(GraphTestCase):
    def setUp(self):
        super().setUp()
        self.calendar = Calendar.objects.create(name="Reckoning", slug="reckoning")
        self.month = CalendarMonth.objects.create(
            calendar=self.calendar, order=1, name="First", length_days=30
        )
        self.fire = page("Fire", type=Page.TYPE_EVENT)

    def instant(self, year):
        return CalendarInstant.objects.create(
            calendar=self.calendar, year=year, month=self.month, day=1
        )

    def test_events_carry_their_years_and_eras_are_offered(self):
        self.data()  # cached before the entry
        span = CalendarSpan.objects.create(
            calendar=self.calendar, start=self.instant(3), end=self.instant(5)
        )
        CalendarEntry.objects.create(calendar=self.calendar, span=span, page=self.fire)
        self.assertEqual(self.data()["nodes"][0]["years"], [[3, 5]])
        Era.objects.create(
            calendar=self.calendar,
            name="Old age",
            start=self.instant(1),
            end=self.instant(9),
        )
        response = self.client.get(reverse("graph"))
        self.assertContains(response, 'data-from="1"')
        self.assertContains(response, 'data-to="9"')

    def test_no_period_without_the_calendar(self):
        row = InstanceSettings.load()
        row.calendar_enabled = False
        row.save()
        self.assertNotContains(self.client.get(reverse("graph")), 'name="from"')


class SiteTests(GraphTestCase):
    def setUp(self):
        super().setUp()
        self.town = page("Town", "[[Harbor]]")
        page("Harbor")
        self.alone = page("Alone")

    def test_only_a_connected_page_has_the_section(self):
        self.assertContains(
            self.client.get("/town/"), f"data.json?around={self.town.pk}"
        )
        self.assertNotContains(self.client.get("/alone/"), "data-graph")

    def test_the_section_is_folded_and_counts_the_neighbours(self):
        page("Inn", "[[Town]]")
        response = self.client.get("/town/")
        self.assertContains(response, '<details class="graph-section"')
        self.assertContains(response, "2 pages")

    def test_a_folder_has_it_too(self):
        folder = page("Folder", "")
        Relation.objects.create(source=folder, target=self.alone)
        self.assertContains(self.client.get("/folder/"), 'data-graph="local"')

    def test_turning_the_module_off_hides_everything(self):
        self.assertContains(self.client.get("/town/"), 'data-nav="graph"')
        row = InstanceSettings.load()
        row.network_enabled = False
        row.save()
        response = self.client.get("/town/")
        self.assertNotContains(response, 'data-nav="graph"')
        self.assertNotContains(response, "data-graph")
        self.assertEqual(self.client.get("/graph/").status_code, 404)
        self.assertEqual(self.client.get("/graph/data.json").status_code, 404)

    def test_the_address_is_reserved(self):
        with self.assertRaisesMessage(Exception, "taken by the site"):
            Page(title="Graph", slug="graph").full_clean()


class TranslatedGraphTests(MultilingualTestCase):
    def test_titles_are_in_the_language_of_the_address(self):
        cache.clear()
        town = page("Town", "[[Harbor]]")
        page("Harbor")
        store(town, "fr", {"title": "Ville"})
        response = self.client.get("/fr/graph/data.json")
        nodes = {node["title"]: node["url"] for node in response.json()["nodes"]}
        self.assertEqual(set(nodes), {"Ville", "Harbor"})
        self.assertEqual(nodes["Ville"], "/fr/town/")
