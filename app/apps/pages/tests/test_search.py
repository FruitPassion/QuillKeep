import io

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from django.utils import translation

from core.visibility import VIS_PRIVATE
from pages import search
from pages.models import Page
from setup.tests.utils import InstanceTestCase, make_settings


def found(query):
    return [pk for pk, _snippet in search.search(query)]


class IndexTests(InstanceTestCase):
    def test_accents_are_ignored(self):
        page = Page.objects.create(title="L'Épée du roi", slug="epee", content_md="x")
        self.assertEqual(found("epee"), [page.pk])
        self.assertEqual(found("ÉPÉE"), [page.pk])

    def test_a_word_is_found_by_its_beginning(self):
        page = Page.objects.create(title="Dragons", slug="d", content_md="Un dragon.")
        self.assertEqual(found("drag"), [page.pk])
        self.assertEqual(found("dra"), [page.pk])

    def test_every_word_is_needed(self):
        both = Page.objects.create(title="Rois", slug="a", content_md="elfe et nain")
        Page.objects.create(title="Autre", slug="b", content_md="elfe seulement")
        self.assertEqual(found("elfe nain"), [both.pk])

    def test_the_title_ranks_before_the_body(self):
        body = Page.objects.create(title="Autre", slug="a", content_md="Un phare ici.")
        title = Page.objects.create(title="Le phare", slug="b", content_md="Rien.")
        self.assertEqual(found("phare"), [title.pk, body.pk])

    def test_unpublished_and_hidden_pages_are_not_indexed(self):
        Page.objects.create(
            title="Brouillon", slug="a", content_md="x", is_published=False
        )
        Page.objects.create(title="Cachée", slug="b", content_md="x", show_in_nav=False)
        self.assertEqual(found("brouillon"), [])
        self.assertEqual(found("cachée"), [])

    def test_the_index_follows_the_page(self):
        page = Page.objects.create(title="Ancien", slug="a", content_md="x")
        self.assertEqual(found("ancien"), [page.pk])
        page.title = "Nouveau"
        page.save()
        self.assertEqual(found("ancien"), [])
        self.assertEqual(found("nouveau"), [page.pk])
        page.is_published = False
        page.save()
        self.assertEqual(found("nouveau"), [])
        page.is_published = True
        page.save()
        self.assertEqual(found("nouveau"), [page.pk])
        page.delete()
        self.assertEqual(found("nouveau"), [])

    def test_markup_is_not_indexed(self):
        Page.objects.create(title="T", slug="a", content_md="**gras** [lien](/x)")
        self.assertEqual(len(found("gras")), 1)
        self.assertEqual(found("strong"), [])

    def test_the_snippet_escapes_html_and_marks_the_match(self):
        Page.objects.create(
            title="T", slug="a", content_md="Voici &lt;b&gt;un&lt;/b&gt; dragon ici."
        )
        ((_pk, snippet),) = search.search("dragon")
        self.assertIn("<mark>dragon</mark>", snippet)
        self.assertNotIn("<b>", snippet)
        self.assertIn("&lt;b&gt;", snippet)

    def test_queries_with_the_syntax_of_fts_do_not_fail(self):
        Page.objects.create(title="T", slug="a", content_md="un dragon")
        for query in (
            '"',
            "*",
            "AND",
            "-x",
            "NEAR(",
            "a:b",
            "(",
            "OR OR",
            "dragon -",
            "",
        ):
            with self.subTest(query):
                search.search(query)
        self.assertEqual(found("   "), [])
        self.assertEqual(found("!!! ???"), [])
        self.assertEqual(len(found('"dragon"')), 1)

    def test_rebuild_index_fills_the_index_again(self):
        page = Page.objects.create(title="Phare", slug="a", content_md="x")
        search.remove_page(page.pk)
        self.assertEqual(found("phare"), [])
        out = io.StringIO()
        call_command("rebuild_index", "--noinput", stdout=out)
        self.assertEqual(found("phare"), [page.pk])
        self.assertEqual(search.count(), 1)
        self.assertIn("1", out.getvalue())


class SearchViewTests(InstanceTestCase):
    def setUp(self):
        translation.activate("en")
        self.addCleanup(translation.deactivate)
        make_settings()
        self.public = Page.objects.create(
            title="Port public", slug="port", content_md="x"
        )
        self.private = Page.objects.create(
            title="Port secret", slug="secret", content_md="x", visibility=VIS_PRIVATE
        )

    def search(self, q="port"):
        return self.client.get(reverse("search"), {"q": q})

    def test_a_visitor_only_sees_what_they_may_read(self):
        response = self.search()
        self.assertContains(response, "Port public")
        self.assertNotContains(response, "Port secret")

    def test_staff_sees_everything(self):
        staff = get_user_model().objects.create_user(
            "s", "s@example.org", "pw", is_staff=True
        )
        self.client.force_login(staff)
        response = self.search()
        self.assertContains(response, "Port public")
        self.assertContains(response, "Port secret")

    def test_the_match_is_highlighted_and_no_result_is_said(self):
        self.assertContains(self.search(), "<mark>Port</mark>", html=False)
        self.assertContains(self.search("zzzz"), "No results")

    def test_hostile_queries_answer_200(self):
        for query in ('"', "*", "AND", "-x", "NEAR(", "<script>"):
            with self.subTest(query):
                self.assertEqual(self.search(query).status_code, 200)
