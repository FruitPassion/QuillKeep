from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType

from campaigns.models import Campaign, Session
from multilingual import context
from multilingual.models import Translation
from multilingual.services import store, texts_of
from pages.models import Page, Tag
from setup.tests.utils import MultilingualTestCase
from timeline.models import (
    Calendar,
    CalendarEntry,
    CalendarInstant,
    CalendarMonth,
    CalendarSpan,
)


class TranslationTestCase(MultilingualTestCase):
    """A small world written in English (the main language), partly translated into French."""

    def setUp(self):
        super().setUp()
        self.region = Page.objects.create(
            title="Region", slug="region", content_md="The region."
        )
        self.keep = Page.objects.create(
            title="Keep", slug="keep", parent=self.region, content_md="The keep."
        )
        self.tower = Page.objects.create(
            title="Tower", slug="tower", parent=self.region, content_md="The tower."
        )
        self.tag = Tag.objects.create(name="Fortress", slug="fortress")
        self.keep.tags.add(self.tag)
        store(self.region, "fr", {"title": "Région", "content_md": "La région."})
        store(self.keep, "fr", {"title": "Donjon", "content_md": "Le donjon."})
        # The tower has a French title only.
        store(self.tower, "fr", {"title": "Tour"})
        store(self.tag, "fr", {"name": "Forteresse"})
        ContentType.objects.get_for_model(
            Page
        )  # warmed: not a query of the tests below


class ReadingTests(TranslationTestCase):
    def test_nothing_changes_while_no_language_is_active(self):
        page = Page.objects.get(pk=self.keep.pk)
        self.assertEqual((page.title, page.content_md), ("Keep", "The keep."))

    def test_the_texts_are_those_of_the_language(self):
        with context.translating("fr"):
            page = Page.objects.get(pk=self.keep.pk)
        self.assertEqual((page.title, page.content_md), ("Donjon", "Le donjon."))
        self.assertFalse(page.translation_missing)

    def test_a_language_with_no_translation_shows_the_main_texts(self):
        with context.translating("de"):
            page = Page.objects.get(pk=self.keep.pk)
        self.assertEqual((page.title, page.content_md), ("Keep", "The keep."))

    def test_a_missing_body_is_said_but_a_missing_title_is_not(self):
        with context.translating("fr"):
            tower = Page.objects.get(pk=self.tower.pk)
            plain = Page.objects.create(title="New", slug="new", content_md="Text")
            plain = Page.objects.get(pk=plain.pk)
        self.assertEqual(tower.title, "Tour")
        self.assertEqual(tower.content_md, "The tower.")
        self.assertTrue(tower.translation_missing)
        self.assertTrue(plain.translation_missing)
        self.assertEqual(plain.title, "New")

    def test_an_empty_body_is_not_missing(self):
        folder = Page.objects.create(title="Folder", slug="folder", content_md="")
        with context.translating("fr"):
            folder = Page.objects.get(pk=folder.pk)
        self.assertFalse(folder.translation_missing)

    def test_a_list_costs_one_query_more_not_one_per_object(self):
        with context.translating("fr"):
            with self.assertNumQueries(2):
                pages = list(Page.objects.order_by("slug"))
        self.assertEqual([page.title for page in pages], ["Donjon", "Région", "Tour"])

    def test_without_a_language_there_is_no_extra_query(self):
        with self.assertNumQueries(1):
            list(Page.objects.all())

    def test_values_are_left_alone(self):
        with context.translating("fr"):
            titles = list(Page.objects.order_by("slug").values_list("title", flat=True))
        self.assertEqual(titles, ["Keep", "Region", "Tower"])


class RelationsTests(TranslationTestCase):
    def test_the_tree_helpers_of_mptt(self):
        with context.translating("fr"):
            keep = Page.objects.get(pk=self.keep.pk)
            # A queryset is translated when it is evaluated, which is inside the request.
            ancestors = list(keep.get_ancestors())
            children = list(Page.objects.get(pk=self.region.pk).get_children())
            breadcrumbs = list(keep.get_ancestors(include_self=True))
        self.assertEqual([page.title for page in ancestors], ["Région"])
        self.assertEqual(sorted(page.title for page in children), ["Donjon", "Tour"])
        self.assertEqual([page.title for page in breadcrumbs], ["Région", "Donjon"])

    def test_a_foreign_key_read_later(self):
        with context.translating("fr"):
            keep = Page.objects.get(pk=self.keep.pk)
            self.assertEqual(keep.parent.title, "Région")

    def test_a_related_manager_and_a_prefetch(self):
        with context.translating("fr"):
            keep = Page.objects.get(pk=self.keep.pk)
            self.assertEqual([tag.name for tag in keep.tags.all()], ["Forteresse"])
            fetched = Page.objects.prefetch_related("tags").get(pk=self.keep.pk)
            self.assertEqual([tag.name for tag in fetched.tags.all()], ["Forteresse"])
            self.assertEqual(
                [page.title for page in Tag.objects.get(pk=self.tag.pk).pages.all()],
                ["Donjon"],
            )

    def test_a_deferred_field_is_left_alone(self):
        with context.translating("fr"):
            page = Page.objects.defer("content_md").get(pk=self.keep.pk)
            self.assertEqual(page.title, "Donjon")
            self.assertNotIn("content_md", page.__dict__)
            # Read later, it is loaded through the same queryset: in the language, too.
            self.assertEqual(page.content_md, "Le donjon.")

    def test_a_chain_of_select_related(self):
        calendar = Calendar.objects.create(name="Reckoning", slug="reckoning")
        month = CalendarMonth.objects.create(
            calendar=calendar, order=1, name="Firstmonth", length_days=30
        )
        start = CalendarInstant.objects.create(
            calendar=calendar, year=1, month=month, day=1
        )
        span = CalendarSpan.objects.create(calendar=calendar, start=start)
        entry = CalendarEntry.objects.create(
            calendar=calendar, span=span, title="The fire", page=self.keep
        )
        store(calendar, "fr", {"name": "Compte"})
        store(month, "fr", {"name": "Premier mois"})
        store(entry, "fr", {"title": "L'incendie"})
        with context.translating("fr"):
            found = CalendarEntry.objects.select_related(
                "span", "span__start", "span__start__month", "calendar", "page"
            ).get(pk=entry.pk)
            self.assertEqual(found.title, "L'incendie")
            self.assertEqual(found.calendar.name, "Compte")
            self.assertEqual(found.span.start.month.name, "Premier mois")
            self.assertEqual(found.page.title, "Donjon")
            # Not selected: read later, still translated.
            self.assertEqual(
                CalendarInstant.objects.get(pk=start.pk).month.name, "Premier mois"
            )

    def test_campaigns_and_sessions(self):
        campaign = Campaign.objects.create(
            title="Road", slug="road", description="A long road."
        )
        session = Session.objects.create(
            campaign=campaign, title="Night", content_md="At night."
        )
        store(campaign, "fr", {"title": "Route"})
        store(session, "fr", {"title": "Nuit", "content_md": "La nuit."})
        with context.translating("fr"):
            found = Session.objects.get(pk=session.pk)
            self.assertEqual((found.title, found.content_md), ("Nuit", "La nuit."))
            self.assertEqual(found.campaign.title, "Route")
            self.assertTrue(found.campaign.translation_missing)  # no description yet


class SavingTests(TranslationTestCase):
    def test_a_translated_object_never_overwrites_the_main_texts(self):
        with context.translating("fr"):
            page = Page.objects.get(pk=self.keep.pk)
            self.assertEqual(page.title, "Donjon")
            with self.assertLogs("multilingual.signals", level="WARNING"):
                page.save()
        stored = Page.objects.get(pk=self.keep.pk)
        self.assertEqual((stored.title, stored.content_md), ("Keep", "The keep."))

    def test_deleting_an_object_deletes_its_translations(self):
        self.assertEqual(Translation.objects.filter(object_id=self.tower.pk).count(), 1)
        self.tower.delete()
        self.assertFalse(
            Translation.objects.filter(
                content_type=ContentType.objects.get_for_model(Page),
                object_id=self.tower.pk,
            ).exists()
        )
        # The others are still there.
        self.assertEqual(texts_of(self.keep, "fr")["title"], "Donjon")


class StoreTests(TranslationTestCase):
    def test_empty_texts_are_not_stored(self):
        store(self.keep, "fr", {"title": "Donjon", "content_md": "   "})
        self.assertEqual(texts_of(self.keep, "fr"), {"title": "Donjon"})

    def test_the_row_goes_when_nothing_is_left(self):
        store(self.tower, "fr", {"title": ""})
        self.assertEqual(texts_of(self.tower, "fr"), {})
        self.assertFalse(
            Translation.objects.filter(
                object_id=self.tower.pk, language="fr", content_type__model="page"
            ).exists()
        )

    def test_only_translatable_fields_are_kept(self):
        store(self.keep, "fr", {"title": "Donjon", "slug": "donjon", "type": "place"})
        self.assertEqual(texts_of(self.keep, "fr"), {"title": "Donjon"})

    def test_an_unknown_language_or_model_is_refused(self):
        with self.assertRaises(ValueError):
            store(self.keep, "xx", {"title": "x"})
        with self.assertRaises(ValueError):
            store(Group(pk=1), "fr", {"name": "x"})

    def test_one_row_per_object_and_language(self):
        store(self.keep, "fr", {"title": "Donjon 2"})
        self.assertEqual(
            Translation.objects.filter(object_id=self.keep.pk, language="fr").count(), 1
        )


class ContextTests(TranslationTestCase):
    def test_the_context_is_restored(self):
        self.assertIsNone(context.active())
        with context.translating("fr"):
            self.assertEqual(context.active(), "fr")
        self.assertIsNone(context.active())
