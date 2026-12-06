from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from unfold.utils import convert_color

from setup.models import InstanceSettings
from setup.palette import palette_from_hex
from setup.tests.utils import InstanceTestCase


class InstanceSettingsAdminTests(InstanceTestCase):
    def setUp(self):
        self.client.force_login(
            get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        )

    def test_list_redirects_to_the_single_form(self):
        response = self.client.get(reverse("admin:setup_instancesettings_changelist"))
        self.assertRedirects(
            response,
            reverse("admin:setup_instancesettings_change", args=[1]),
            fetch_redirect_response=False,
        )
        self.assertEqual(InstanceSettings.objects.count(), 1)

    def test_cannot_add_or_delete(self):
        InstanceSettings.load()
        self.assertEqual(
            self.client.get(reverse("admin:setup_instancesettings_add")).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                reverse("admin:setup_instancesettings_delete", args=[1])
            ).status_code,
            403,
        )

    def test_admin_header_and_accent_follow_the_instance(self):
        InstanceSettings.objects.create(site_name="Mon monde", primary_color="#b91c1c")
        html = self.client.get(reverse("admin:index")).content.decode()
        self.assertIn("Mon monde", html)
        # Unfold's accent is the instance colour (the 600 step), not the old hard-coded blue.
        self.assertIn(convert_color(palette_from_hex("#b91c1c")["600"]), html)
        self.assertNotIn(convert_color("#2563eb"), html)

    def test_admin_keeps_every_theme_colour(self):
        # Without the "font" colours of Unfold, the text of the whole admin turns black.
        response = self.client.get(reverse("admin:index"))
        colors = response.context["colors"]
        self.assertEqual(set(colors), {"base", "primary", "font"})
        for name in ("default-light", "default-dark", "important-dark", "subtle-dark"):
            self.assertContains(response, f"--color-font-{name}: ")
        self.assertContains(response, "--color-base-300: ")

    @override_settings(INSTANCE_OVERRIDES={"tagline": "Tagline from the environment"})
    def test_a_field_fixed_by_the_environment_shows_the_value_in_effect(self):
        InstanceSettings.objects.create(tagline="Stored tagline")
        url = reverse("admin:setup_instancesettings_change", args=[1])
        response = self.client.get(url)
        self.assertContains(response, "Tagline from the environment")
        self.assertNotContains(response, "Stored tagline")
        # Displaying it did not write it to the database.
        self.client.post(
            url,
            {
                "theme": "classic",
                "background_veil": "medium",
                "banner_fit": "cover",
                "banner_position": "center",
                "primary_color": "#7c3aed",
                "registration_mode": "closed",
            },
        )
        self.assertEqual(InstanceSettings.load().tagline, "Stored tagline")

    def test_save_updates_the_settings(self):
        InstanceSettings.load()
        response = self.client.post(
            reverse("admin:setup_instancesettings_change", args=[1]),
            {
                "site_name": "Renamed",
                "default_language": "en",
                "tagline": "",
                "meta_description": "",
                "theme": "classic",
                "background_veil": "medium",
                "banner_fit": "cover",
                "banner_position": "center",
                "primary_color": "#7c3aed",
                "footer_text": "Bye",
                "public_read": "on",
                "registration_mode": "closed",
            },
        )
        self.assertEqual(response.status_code, 302)
        row = InstanceSettings.load()
        self.assertEqual(
            (row.site_name, row.primary_color, row.footer_text),
            ("Renamed", "#7c3aed", "Bye"),
        )

    @override_settings(INSTANCE_OVERRIDES={"site_name": "Forced"})
    def test_environment_fields_are_read_only(self):
        InstanceSettings.objects.create(site_name="From admin")
        url = reverse("admin:setup_instancesettings_change", args=[1])
        response = self.client.get(url)
        self.assertContains(response, "SITE_NAME")
        self.assertNotContains(response, 'name="site_name"')
        self.client.post(url, {"site_name": "Hacked", "primary_color": "#7c3aed"})
        self.assertEqual(InstanceSettings.load().site_name, "From admin")

    def test_discord_secret_is_never_sent_back_and_blank_keeps_it(self):
        InstanceSettings.objects.create(
            discord_client_id="cid", discord_secret="very-secret-value"
        )
        url = reverse("admin:setup_instancesettings_change", args=[1])
        self.assertNotContains(self.client.get(url), "very-secret-value")
        data = {
            "site_name": "X",
            "default_language": "en",
            "theme": "classic",
            "background_veil": "medium",
            "banner_fit": "cover",
            "banner_position": "center",
            "primary_color": "#7c3aed",
            "public_read": "on",
            "registration_mode": "closed",
            "discord_client_id": "cid2",
            "discord_secret": "",
        }
        self.client.post(url, data)
        row = InstanceSettings.load()
        self.assertEqual(
            (row.discord_client_id, row.discord_secret), ("cid2", "very-secret-value")
        )
        self.client.post(url, {**data, "discord_secret": "new-secret"})
        self.assertEqual(InstanceSettings.load().discord_secret, "new-secret")

    def test_the_redirect_url_to_register_at_discord_is_shown(self):
        InstanceSettings.load()
        html = self.client.get(
            reverse("admin:setup_instancesettings_change", args=[1])
        ).content.decode()
        self.assertIn("/accounts/discord/login/callback/", html)

    @override_settings(INSTANCE_OVERRIDES={"discord_secret": "env-secret-value"})
    def test_a_secret_fixed_by_the_environment_has_no_field(self):
        InstanceSettings.objects.create(discord_secret="stale-secret-value")
        html = self.client.get(
            reverse("admin:setup_instancesettings_change", args=[1])
        ).content.decode()
        self.assertNotIn('name="discord_secret"', html)
        self.assertNotIn("stale-secret-value", html)
        self.assertNotIn("env-secret-value", html)
