from unittest import mock

from django.utils import translation

from multilingual import context
from multilingual.services import store
from pages import search
from pages.models import Page
from setup.models import InstanceSettings
from setup.status import search_index_counts
from setup.tests.utils import InstanceTestCase, MultilingualTestCase, make_settings


def found(query, language):
    with translation.override(language):
        return [pk for pk, _snippet in search.search(query)]


class SearchByLanguageTests(MultilingualTestCase):
    def setUp(self):
        super().setUp()
        make_settings(default_language="en")
        self.keep = Page.objects.create(
            title="Keep", slug="keep", content_md="A great fortress."
        )
        self.tower = Page.objects.create(
            title="Tower", slug="tower", content_md="A tall tower."
        )
        store(
            self.keep, "fr", {"title": "Donjon", "content_md": "Une grande forteresse."}
        )

    def test_each_language_searches_its_own_texts(self):
        self.assertEqual(found("donjon", "fr"), [self.keep.pk])
        self.assertEqual(found("forteresse", "fr"), [self.keep.pk])
        self.assertEqual(found("donjon", "en"), [])
        self.assertEqual(found("fortress", "en"), [self.keep.pk])
        self.assertEqual(found("fortress", "fr"), [])

    def test_a_page_without_translation_is_found_by_its_main_text(self):
        self.assertEqual(found("tower", "fr"), [self.tower.pk])
        self.assertEqual(found("tower", "en"), [self.tower.pk])

    def test_a_page_translated_in_part(self):
        store(self.tower, "fr", {"title": "Tour"})
        self.assertEqual(found("tour", "fr"), [self.tower.pk])
        self.assertEqual(
            found("tall", "fr"), [self.tower.pk]
        )  # the text is still English

    def test_a_translation_saved_is_indexed_at_once(self):
        self.assertEqual(found("tour", "fr"), [])
        store(self.tower, "fr", {"title": "Tour", "content_md": "Une haute tour."})
        self.assertEqual(found("haute", "fr"), [self.tower.pk])
        store(self.tower, "fr", {"title": "Tour"})
        self.assertEqual(found("haute", "fr"), [])

    def test_a_translation_deleted_goes_back_to_the_main_text(self):
        store(self.keep, "fr", {})
        self.assertEqual(found("donjon", "fr"), [])
        self.assertEqual(found("keep", "fr"), [self.keep.pk])

    def test_the_search_page_of_a_language(self):
        response = self.client.get("/fr/search/", {"q": "donjon"})
        self.assertContains(response, "Donjon")
        self.assertNotContains(
            self.client.get("/en/search/", {"q": "donjon"}), "Donjon"
        )

    def test_one_row_per_page_and_language(self):
        self.assertEqual(search.count(), 4)
        self.assertEqual(search.rebuild(), 2)
        self.assertEqual(search.count(), 4)
        self.assertEqual(search_index_counts(), (4, 4))
        self.assertEqual(found("donjon", "fr"), [self.keep.pk])

    def test_a_page_deleted_leaves_every_language(self):
        self.keep.delete()
        self.assertEqual(search.count(), 2)
        self.assertEqual(found("donjon", "fr"), [])

    def test_the_search_of_another_language_than_the_main_one_in_the_index(self):
        with context.translating("fr"), translation.override("fr"):
            self.assertEqual([pk for pk, _ in search.search("donjon")], [self.keep.pk])

    def test_a_language_the_site_does_not_have_searches_the_main_one(self):
        self.assertEqual(found("fortress", "de"), [self.keep.pk])


class FollowingTheModuleTests(InstanceTestCase):
    """The index has one row per language when the module is on, one when it is off."""

    def setUp(self):
        make_settings(default_language="en")
        self.keep = Page.objects.create(
            title="Keep", slug="keep", content_md="Fortress"
        )
        store(self.keep, "fr", {"title": "Donjon"})

    def switch(self, **fields):
        row = InstanceSettings.objects.get(pk=1)
        for name, value in fields.items():
            setattr(row, name, value)
        with self.captureOnCommitCallbacks(execute=True):
            row.save()

    def test_off(self):
        self.assertEqual(search.count(), 1)
        self.assertEqual(found("donjon", "fr"), [])

    def test_turning_the_module_on_adds_the_other_languages(self):
        self.switch(multilingual_enabled=True)
        self.assertEqual(search.count(), 2)
        self.assertEqual(found("donjon", "fr"), [self.keep.pk])

    def test_turning_it_off_again_drops_them(self):
        self.switch(multilingual_enabled=True)
        self.switch(multilingual_enabled=False)
        self.assertEqual(search.count(), 1)

    def test_changing_the_main_language_reindexes_it(self):
        self.switch(default_language="fr")
        self.assertEqual(found("keep", "fr"), [self.keep.pk])
        self.assertEqual(
            found("keep", "en"), [self.keep.pk]
        )  # the language of the site, now fr

    def test_other_changes_do_not_rebuild(self):
        with mock.patch("pages.search.rebuild") as rebuild:
            self.switch(tagline="x")
        rebuild.assert_not_called()

    def test_the_status_page_expects_a_row_per_language(self):
        self.assertEqual(search_index_counts(), (1, 1))
        make_settings(
            multilingual_enabled=True
        )  # the index is not rebuilt: it is out of date
        self.assertEqual(search_index_counts(), (1, 2))
