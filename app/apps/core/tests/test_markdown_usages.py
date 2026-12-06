import inspect
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db.models.signals import post_save
from django.test import TestCase

from campaigns.models import Campaign, Session
from core.models import MarkdownImage, MarkdownImageUsage
from core.utils.signal_helper import MARKDOWN_FIELDS
from maps.models import MapMarker
from pages.models import Page
from timeline.models import CalendarEntry


class MarkdownImageUsageTests(TestCase):
    """The Markdown editor is on every `*_md` field: each one must keep its images 'used'."""

    def test_every_markdown_field_of_the_models_is_tracked(self):
        tracked = {
            (name, field)
            for name, fields in MARKDOWN_FIELDS.items()
            for field in fields
        }
        project_models = [
            model
            for model in apps.get_models()
            if Path(inspect.getfile(model)).is_relative_to(
                settings.BASE_DIR.parent / "apps"
            )
        ]
        self.assertIn(
            Page, project_models
        )  # the filter above must keep selecting something
        for model in project_models:
            for field in model._meta.get_fields():
                if getattr(field, "name", "").endswith("_md"):
                    self.assertIn(
                        (model.__name__, field.name),
                        tracked,
                        f"{model.__name__}.{field.name}",
                    )

    def test_calendar_entry_is_synced_on_save(self):
        self.assertTrue(post_save.has_listeners(CalendarEntry))

    def test_plain_text_descriptions_are_not_tracked(self):
        # Campaigns and map markers hold plain text: no image, so nothing to track.
        self.assertNotIn("Campaign", MARKDOWN_FIELDS)
        self.assertNotIn("MapMarker", MARKDOWN_FIELDS)
        self.assertFalse(post_save.has_listeners(MapMarker))

    def test_session_content_keeps_its_image(self):
        image = MarkdownImage.objects.create(file="markdown_images/pic.webp")
        campaign = Campaign.objects.create(title="C", slug="c")
        session = Session.objects.create(
            campaign=campaign,
            title="T",
            content_md="![](/media/markdown_images/pic.webp)",
        )
        usage = MarkdownImageUsage.objects.get(image=image)
        self.assertEqual(usage.object_id, session.pk)
        self.assertEqual(usage.content_type, ContentType.objects.get_for_model(Session))
        self.assertEqual(usage.field_name, "content_md")


class TranslatedMarkdownUsageTests(TestCase):
    """An image shown only in a translation is used: it must not be reported or deleted."""

    def setUp(self):
        from pages.models import Page

        self.image = MarkdownImage.objects.create(file="markdown_images/tr.webp")
        self.page = Page.objects.create(
            title="Keep", slug="keep", content_md="No image"
        )

    def usages(self):
        return MarkdownImageUsage.objects.filter(image=self.image)

    def test_an_image_in_a_translation_is_used(self):
        from multilingual.services import store

        store(self.page, "fr", {"content_md": "![](/media/markdown_images/tr.webp)"})
        self.assertEqual(self.usages().count(), 1)

    def test_removing_it_from_the_text_frees_the_image(self):
        from multilingual.services import store

        store(self.page, "fr", {"content_md": "![](/media/markdown_images/tr.webp)"})
        store(self.page, "fr", {"content_md": "Plain"})
        self.assertFalse(MarkdownImage.objects.filter(pk=self.image.pk).exists())

    def test_deleting_the_page_deletes_the_translation_and_the_usage(self):
        from multilingual.services import store

        store(self.page, "fr", {"content_md": "![](/media/markdown_images/tr.webp)"})
        self.page.delete()
        self.assertFalse(MarkdownImage.objects.filter(pk=self.image.pk).exists())

    def test_the_rescan_counts_translations(self):
        from core.utils.admin_helper import scan_translations
        from multilingual.models import Translation

        store_text = "![](/media/markdown_images/tr.webp)"
        Translation.objects.create(
            content_type=ContentType.objects.get_for_model(type(self.page)),
            object_id=self.page.pk,
            language="fr",
            data={"content_md": store_text, "title": "x"},
        )
        MarkdownImageUsage.objects.all().delete()
        self.assertEqual(scan_translations(), 1)
