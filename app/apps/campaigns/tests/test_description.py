from importlib import import_module

from django.apps import apps
from django.contrib.contenttypes.models import ContentType

from campaigns.models import Campaign
from core.models import MarkdownImage, MarkdownImageUsage
from multilingual.models import Translation
from setup.tests.utils import InstanceTestCase, make_settings


class DescriptionTests(InstanceTestCase):
    def setUp(self):
        make_settings()

    def test_the_description_is_plain_text_with_its_line_breaks(self):
        Campaign.objects.create(
            title="Road",
            slug="road",
            description="**Bold** <script>alert(1)</script>\nSecond line",
        )
        html = self.client.get("/campaigns/road/").content.decode()
        self.assertIn("**Bold**", html)  # no Markdown
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("<br>Second line", html)

    def test_no_description_no_block(self):
        Campaign.objects.create(title="Road", slug="road")
        html = self.client.get("/campaigns/road/").content.decode()
        self.assertNotIn("prose prose-zinc", html)


class ConversionTests(InstanceTestCase):
    """The migrations that made the descriptions plain text turn the old Markdown into text."""

    def convert(self, app_label, migration):
        module = import_module(f"{app_label}.migrations.{migration}")
        module.to_plain_text(apps, None)

    def test_campaign_markdown_and_translations_become_text(self):
        campaign = Campaign.objects.create(
            title="Road",
            slug="road",
            description="A **long** road.\n\n:::gm Hush\nthe villain\n:::\n\nEnd",
        )
        content_type = ContentType.objects.get_for_model(Campaign)
        translation = Translation.objects.create(
            content_type=content_type,
            object_id=campaign.pk,
            language="fr",
            data={"title": "Route", "description_md": "Une *longue* route."},
        )
        image = MarkdownImage.objects.create(file="markdown_images/x.webp")
        MarkdownImageUsage.objects.create(
            image=image,
            content_type=content_type,
            object_id=campaign.pk,
            field_name="description_md",
        )

        self.convert("campaigns", "0006_plain_description")

        campaign.refresh_from_db()
        self.assertIn("A long road.", campaign.description)
        self.assertNotIn("**", campaign.description)
        self.assertNotIn("villain", campaign.description)
        translation.refresh_from_db()
        self.assertEqual(
            translation.data, {"title": "Route", "description": "Une longue route."}
        )
        self.assertFalse(MarkdownImageUsage.objects.filter(image=image).exists())
