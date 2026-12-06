import re

from django.conf import settings
from django.test import RequestFactory, override_settings
from django.urls import reverse

from setup.models import InstanceSettings
from setup.services import DEFAULT_LOGO, get_instance_settings
from setup.tests.utils import InstanceTestCase, make_settings


class InstanceSettingsServiceTests(InstanceTestCase):
    def test_defaults_without_a_row(self):
        config = get_instance_settings()
        self.assertEqual(config.site_name, "Quillkeep")
        self.assertEqual(config.primary_color, "#2563eb")
        self.assertEqual(config.favicon_url, config.logo_url)
        self.assertEqual(config.locked, {})
        # Without a tagline, the meta description falls back to a generic sentence.
        self.assertTrue(config.meta_description)

    def test_database_values_are_used(self):
        make_settings(site_name="Mon monde", tagline="Un wiki", primary_color="#B91C1C")
        config = get_instance_settings()
        self.assertEqual(config.site_name, "Mon monde")
        self.assertEqual(config.tagline, "Un wiki")
        self.assertEqual(config.meta_description, "Un wiki")
        self.assertEqual(config.primary_color, "#b91c1c")

    @override_settings(
        INSTANCE_OVERRIDES={"site_name": "Forced", "primary_color": "#16a34a"}
    )
    def test_environment_wins_over_the_database(self):
        make_settings(site_name="From admin", primary_color="#b91c1c")
        config = get_instance_settings()
        self.assertEqual(config.site_name, "Forced")
        self.assertEqual(config.primary_color, "#16a34a")
        self.assertEqual(
            config.locked,
            {"site_name": "SITE_NAME", "primary_color": "SITE_PRIMARY_COLOR"},
        )

    @override_settings(INSTANCE_OVERRIDES={"primary_color": "nope"})
    def test_invalid_colour_falls_back_to_the_default(self):
        self.assertEqual(get_instance_settings().primary_color, "#2563eb")

    def test_resolved_once_per_request(self):
        make_settings()
        request = RequestFactory().get("/")
        first = get_instance_settings(request)
        with self.assertNumQueries(0):
            second = get_instance_settings(request)
        self.assertIs(first, second)

    @override_settings(
        CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    )
    def test_kept_between_requests_until_the_settings_change(self):
        row = make_settings(site_name="First")
        self.assertEqual(get_instance_settings().site_name, "First")
        with self.assertNumQueries(0):
            self.assertIs(get_instance_settings(), get_instance_settings())
        row.site_name = "Second"
        row.save()
        self.assertEqual(get_instance_settings().site_name, "Second")

    def test_the_theme_css_declares_every_accent_step(self):
        css = get_instance_settings().theme_css
        for step in ("50", "600", "950"):
            self.assertRegex(css, rf"--accent-{step}:\s*#")

    def test_singleton(self):
        InstanceSettings.load()
        InstanceSettings(site_name="Other").save()
        self.assertEqual(InstanceSettings.objects.count(), 1)
        InstanceSettings.load().delete()
        self.assertEqual(InstanceSettings.objects.count(), 1)


class InstanceTemplatesTests(InstanceTestCase):
    def test_login_page_shows_the_instance_name(self):
        make_settings(site_name="Mon monde", primary_color="#b91c1c")
        html = self.client.get(reverse("account_login")).content.decode()
        self.assertIn("Mon monde", html)
        self.assertIn("#b91c1c", html)

    def test_context_processor_exposes_the_software_name(self):
        make_settings()
        response = self.client.get(reverse("account_login"))
        self.assertEqual(response.context["PROJECT_NAME"], "Quillkeep")
        self.assertEqual(response.context["instance"].site_name, "Quillkeep")

    def test_public_layout_uses_the_instance_identity(self):
        make_settings(
            site_name="Mon monde",
            tagline="Un wiki",
            footer_text="Fait par la table",
            primary_color="#b91c1c",
        )
        response = self.client.get(reverse("calendar"), follow=True)
        html = response.content.decode()
        self.assertRegex(html, r"- Mon monde\s*</title>")
        self.assertIn('content="Un wiki"', html)
        self.assertIn("Fait par la table", html)
        self.assertIn("--accent-600:#b91c1c;", html)

    def test_default_logo_has_an_intrinsic_size(self):
        # Without width and height, the header image (auto sized) collapses to nothing.
        svg = (settings.BASE_DIR.parent / "static" / DEFAULT_LOGO).read_text()
        root = re.search(r"<svg[^>]*>", svg).group()
        self.assertIn(" width=", root)
        self.assertIn(" height=", root)
