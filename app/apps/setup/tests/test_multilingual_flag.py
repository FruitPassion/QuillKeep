from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse

from setup.models import InstanceSettings
from setup.modules import MULTILINGUAL, hidden_apps, is_enabled
from setup.services import get_instance_settings, get_setup_token
from setup.tests.test_setup import STRONG_PASSWORD, TemporaryDataDir
from setup.tests.utils import InstanceTestCase, make_settings


class MultilingualFlagTests(InstanceTestCase):
    def test_off_by_default(self):
        make_settings()
        self.assertFalse(is_enabled(MULTILINGUAL))
        self.assertIn("multilingual", hidden_apps())

    def test_off_before_any_row_exists(self):
        self.assertFalse(get_instance_settings().multilingual_enabled)

    def test_turned_on_from_the_settings(self):
        make_settings(multilingual_enabled=True)
        self.assertTrue(is_enabled(MULTILINGUAL))
        self.assertNotIn("multilingual", hidden_apps())

    @override_settings(INSTANCE_OVERRIDES={"multilingual_enabled": True})
    def test_the_environment_wins_over_the_admin(self):
        make_settings(multilingual_enabled=False)
        config = get_instance_settings()
        self.assertTrue(config.multilingual_enabled)
        self.assertEqual(config.locked["multilingual_enabled"], "ENABLE_MULTILINGUAL")

    @override_settings(INSTANCE_OVERRIDES={"multilingual_enabled": False})
    def test_the_environment_can_force_it_off(self):
        make_settings(multilingual_enabled=True)
        self.assertFalse(get_instance_settings().multilingual_enabled)


class LanguageMenuTests(InstanceTestCase):
    def test_the_menu_is_only_there_when_the_module_is_on(self):
        make_settings(default_language="en")
        self.assertNotContains(self.client.get("/"), 'data-nav="language"')
        make_settings(default_language="en", multilingual_enabled=True)
        response = self.client.get("/", follow=True)
        self.assertContains(response, 'data-nav="language"')


class AdminToggleTests(InstanceTestCase):
    def test_the_switch_is_in_the_modules_section(self):
        make_settings()
        self.client.force_login(
            get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        )
        url = reverse("admin:setup_instancesettings_change", args=[1])
        self.assertContains(self.client.get(url), 'name="multilingual_enabled"')

    def test_the_language_of_the_site_cannot_be_left_empty(self):
        make_settings()
        self.client.force_login(
            get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        )
        url = reverse("admin:setup_instancesettings_change", args=[1])
        response = self.client.get(url)
        self.assertNotContains(response, "Browser language")
        field = response.context["adminform"].form.fields["default_language"]
        self.assertTrue(field.required)
        self.assertNotIn("", [value for value, _label in field.choices])


class WizardTests(TemporaryDataDir):
    def configure(self, **overrides):
        self.client.post(
            reverse("setup:welcome"),
            {"token": get_setup_token(), "language": "en"},
        )
        return self.client.post(
            reverse("setup:configure"),
            {
                "username": "gm",
                "email": "gm@example.com",
                "password1": STRONG_PASSWORD,
                "password2": STRONG_PASSWORD,
                "site_name": "World",
                "theme": "classic",
                "primary_color": "#0e7490",
                "public_read": "on",
                "registration_mode": "closed",
                **overrides,
            },
        )

    def test_off_unless_asked_for(self):
        self.configure()
        self.assertFalse(InstanceSettings.load().multilingual_enabled)

    def test_can_be_turned_on_at_setup(self):
        self.configure(multilingual_enabled="on")
        self.assertTrue(InstanceSettings.load().multilingual_enabled)

    def test_the_step_offers_it_unchecked(self):
        self.client.post(
            reverse("setup:welcome"),
            {"token": get_setup_token(), "language": "en"},
        )
        response = self.client.get(reverse("setup:configure"))
        self.assertFalse(response.context["form"]["multilingual_enabled"].value())
