import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from accounts.models import AllowedDiscordUser
from setup.forms import COLOR_CLASS, FILE_CLASS, INPUT_CLASS
from setup.models import InstanceSettings
from setup.services import (
    get_discord_credentials,
    get_instance_settings,
    get_setup_token,
)
from setup.tests.utils import InstanceTestCase, MultilingualTestCase, make_settings

User = get_user_model()

STRONG_PASSWORD = "correct-horse-battery-staple-42"


class TemporaryDataDir(InstanceTestCase):
    """Tests that read or write the setup token file get their own DATA_DIR."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data_dir = Path(tmp.name)
        override = override_settings(DATA_DIR=self.data_dir, SETUP_TOKEN="")
        override.enable()
        self.addCleanup(override.disable)


class SetupRequiredMiddlewareTests(TemporaryDataDir):
    def test_pages_redirect_to_the_setup_until_it_is_done(self):
        for url in ("/", "/fr/", "/accounts/login/", "/admin/"):
            response = self.client.get(url)
            self.assertRedirects(response, "/setup/", fetch_redirect_response=False)

    def test_health_check_and_setup_stay_reachable(self):
        self.assertEqual(self.client.get("/healthz").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/setup/").status_code, 200)

    def test_nothing_is_intercepted_once_set_up(self):
        make_settings()
        self.assertEqual(self.client.get(reverse("account_login")).status_code, 200)

    def test_an_existing_administrator_counts_as_set_up(self):
        # A superuser made by hand, or restored from a backup, must not be offered the setup screen.
        User.objects.create_superuser("root", "r@example.com", "pw")
        self.assertTrue(get_instance_settings().setup_complete)
        self.assertEqual(self.client.get("/setup/", follow=True).status_code, 404)
        self.assertEqual(self.client.get(reverse("account_login")).status_code, 200)


class SetupTokenTests(TemporaryDataDir):
    def test_generated_once_and_stored(self):
        token = get_setup_token()
        self.assertGreaterEqual(len(token), 24)
        self.assertEqual(get_setup_token(), token)
        self.assertEqual((self.data_dir / "setup_token").read_text(), token)
        self.assertEqual((self.data_dir / "setup_token").stat().st_mode & 0o777, 0o600)

    @override_settings(SETUP_TOKEN="from-the-environment")
    def test_environment_wins(self):
        self.assertEqual(get_setup_token(), "from-the-environment")
        self.assertFalse((self.data_dir / "setup_token").exists())


class SetupWizardTests(TemporaryDataDir):
    def welcome(self, token=None, language="en"):
        return self.client.post(
            reverse("setup:welcome"),
            {"token": token or get_setup_token(), "language": language},
        )

    def configure_data(self, **overrides):
        data = {
            "username": "gm",
            "email": "gm@example.com",
            "password1": STRONG_PASSWORD,
            "password2": STRONG_PASSWORD,
            "site_name": "Mon monde",
            "tagline": "Un wiki",
            "theme": "classic",
            "primary_color": "#0e7490",
            "public_read": "on",
            "registration_mode": "closed",
            "campaigns_enabled": "on",
            "calendar_enabled": "on",
        }
        data.update(overrides)
        return data

    def test_wrong_token_is_refused(self):
        response = self.welcome(token="nope")
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.context["form"].errors)
        self.assertNotIn("setup_token_ok", self.client.session)

    def test_right_token_opens_step_two_and_sets_the_language(self):
        response = self.welcome(language="en")
        self.assertRedirects(
            response, reverse("setup:configure"), fetch_redirect_response=False
        )
        self.assertEqual(response.cookies["django_language"].value, "en")

    def test_step_two_needs_the_token(self):
        response = self.client.get(reverse("setup:configure"))
        self.assertRedirects(
            response, reverse("setup:welcome"), fetch_redirect_response=False
        )

    def test_full_setup(self):
        token_file = self.data_dir / "setup_token"
        self.welcome(language="en")
        self.assertTrue(token_file.exists())
        response = self.client.post(reverse("setup:configure"), self.configure_data())
        self.assertRedirects(
            response, reverse("setup:discord"), fetch_redirect_response=False
        )

        user = User.objects.get(username="gm")
        self.assertTrue(user.is_staff and user.is_superuser)
        self.assertTrue(user.check_password(STRONG_PASSWORD))
        row = InstanceSettings.load()
        self.assertEqual(
            (row.site_name, row.tagline, row.primary_color, row.default_language),
            ("Mon monde", "Un wiki", "#0e7490", "en"),
        )
        self.assertIsNotNone(row.setup_completed_at)
        self.assertFalse(token_file.exists())
        # Logged in, and the setup is gone for good.
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
        self.assertEqual(self.client.get("/setup/", follow=True).status_code, 404)
        self.assertEqual(
            self.client.get("/setup/configure/", follow=True).status_code, 404
        )

    def test_weak_or_mismatched_passwords_are_refused(self):
        self.welcome()
        for data in (
            self.configure_data(password1="123", password2="123"),
            self.configure_data(password2="something-else-entirely-42"),
            self.configure_data(email=""),
            self.configure_data(primary_color="blue"),
        ):
            response = self.client.post(reverse("setup:configure"), data)
            self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())
        self.assertFalse(get_instance_settings().setup_complete)

    @override_settings(INSTANCE_OVERRIDES={"site_name": "Forced"})
    def test_values_forced_by_the_environment_are_kept(self):
        self.welcome()
        self.assertContains(self.client.get(reverse("setup:configure")), "SITE_NAME")
        self.client.post(
            reverse("setup:configure"), self.configure_data(site_name="Hacked")
        )
        self.assertEqual(get_instance_settings().site_name, "Forced")

    def test_access_and_module_choices_are_saved(self):
        self.welcome()
        response = self.client.post(
            reverse("setup:configure"),
            self.configure_data(
                registration_mode="open",
                public_read="",
                campaigns_enabled="",
                calendar_enabled="on",
            ),
        )
        self.assertEqual(response.status_code, 302)
        row = InstanceSettings.load()
        self.assertEqual(row.registration_mode, "open")
        self.assertFalse(row.public_read)
        self.assertFalse(row.campaigns_enabled)
        self.assertTrue(row.calendar_enabled)

    def test_step_two_offers_the_modules_and_no_discord(self):
        self.welcome()
        response = self.client.get(reverse("setup:configure"))
        for name in ("campaigns_enabled", "calendar_enabled"):
            self.assertContains(response, f'name="{name}"')
        self.assertNotContains(response, "discord")

    @override_settings(INSTANCE_OVERRIDES={"calendar_enabled": False})
    def test_a_module_fixed_by_the_environment_cannot_be_chosen(self):
        self.welcome()
        response = self.client.get(reverse("setup:configure"))
        self.assertContains(response, "ENABLE_CALENDAR")
        self.assertTrue(response.context["form"].fields["calendar_enabled"].disabled)
        self.client.post(
            reverse("setup:configure"), self.configure_data(calendar_enabled="on")
        )
        self.assertFalse(get_instance_settings().calendar_enabled)

    def test_cannot_run_twice(self):
        self.welcome()
        self.client.post(reverse("setup:configure"), self.configure_data())
        other = self.client_class()
        response = other.post(
            reverse("setup:welcome"), {"token": "x", "language": "en"}, follow=True
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(User.objects.count(), 1)


class DiscordStepTests(TemporaryDataDir):
    """Step 3, offered to the administrator who has just created the wiki."""

    url = "/setup/discord/"
    application = {"discord_client_id": "123", "discord_secret": "s3cret"}

    def create_the_wiki(self):
        self.client.post(
            reverse("setup:welcome"), {"token": get_setup_token(), "language": "en"}
        )
        self.client.post(
            reverse("setup:configure"),
            {
                "username": "gm",
                "email": "gm@example.com",
                "password1": STRONG_PASSWORD,
                "password2": STRONG_PASSWORD,
                "site_name": "Mon monde",
                "theme": "classic",
                "primary_color": "#0e7490",
                "registration_mode": "closed",
            },
        )

    def assert_finished(self, response):
        self.assertRedirects(
            response, reverse("admin:index"), fetch_redirect_response=False
        )
        # Once only.
        self.assertEqual(self.client.get(self.url, follow=True).status_code, 404)

    def test_follows_step_two_and_the_wiki_already_works(self):
        self.create_the_wiki()
        response = self.client.get(self.url)
        self.assertContains(response, 'name="discord_client_id"')
        self.assertContains(response, "/accounts/discord/login/callback/")
        self.assertTrue(get_instance_settings().setup_complete)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_save(self):
        self.create_the_wiki()
        response = self.client.post(
            self.url, {**self.application, "discord_id": "123456789012345678"}
        )
        self.assert_finished(response)
        row = InstanceSettings.load()
        self.assertEqual((row.discord_client_id, row.discord_secret), ("123", "s3cret"))
        admin = User.objects.get(username="gm")
        self.assertEqual(admin.alloweddiscorduser.discord_id, "123456789012345678")

    def test_skip_saves_nothing_even_with_a_half_filled_form(self):
        self.create_the_wiki()
        response = self.client.post(self.url, {"discord_client_id": "123", "skip": "1"})
        self.assert_finished(response)
        self.assertEqual(InstanceSettings.load().discord_client_id, "")
        self.assertFalse(AllowedDiscordUser.objects.exists())

    def test_needs_both_the_id_and_the_secret(self):
        self.create_the_wiki()
        for data in ({"discord_client_id": "123"}, {"discord_secret": "s3cret"}):
            response = self.client.post(self.url, data)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["form"].non_field_errors())
        self.assertEqual(InstanceSettings.load().discord_client_id, "")

    def test_a_wrong_discord_user_id_is_refused(self):
        self.create_the_wiki()
        response = self.client.post(self.url, {"discord_id": "not-a-number"})
        self.assertIn("discord_id", response.context["form"].errors)

    def test_only_for_the_administrator_who_just_created_the_wiki(self):
        make_settings()
        other = User.objects.create_superuser("root", "r@example.com", "pw")
        # Anonymous visitor, then an administrator who did not go through the setup.
        self.assertEqual(self.client.get(self.url, follow=True).status_code, 404)
        response = self.client.post(self.url, self.application, follow=True)
        self.assertEqual(response.status_code, 404)
        self.client.force_login(other)
        self.assertEqual(self.client.get(self.url, follow=True).status_code, 404)
        self.assertEqual(InstanceSettings.load().discord_client_id, "")

    @override_settings(
        INSTANCE_OVERRIDES={"discord_client_id": "env-id", "discord_secret": "env-sec"}
    )
    def test_an_application_fixed_by_the_environment_is_not_asked(self):
        self.create_the_wiki()
        response = self.client.get(self.url)
        self.assertNotContains(response, 'name="discord_client_id"')
        self.assertNotContains(response, 'name="discord_secret"')
        self.assertContains(response, 'name="discord_id"')

    @override_settings(INSTANCE_OVERRIDES={"discord_client_id": "env-id"})
    def test_only_what_the_environment_fixes_is_hidden(self):
        self.create_the_wiki()
        response = self.client.get(self.url)
        self.assertNotContains(response, 'name="discord_client_id"')
        self.assertContains(response, 'name="discord_secret"')
        self.assert_finished(self.client.post(self.url, {"discord_secret": "typed"}))
        self.assertEqual(get_discord_credentials(), ("env-id", "typed"))


class InstanceLanguageMiddlewareTests(MultilingualTestCase):
    def go(self, accept=None, **extra):
        headers = {"HTTP_ACCEPT_LANGUAGE": accept} if accept else {}
        return self.client.get("/", **headers, **extra)

    def test_default_language_applies_when_the_browser_asks_for_nothing_available(self):
        make_settings(default_language="en")
        self.assertRedirects(self.go("de"), "/en/", fetch_redirect_response=False)
        self.assertRedirects(self.go(), "/en/", fetch_redirect_response=False)
        make_settings(default_language="fr")
        self.assertRedirects(self.go("de"), "/fr/", fetch_redirect_response=False)

    def test_an_available_browser_language_still_wins(self):
        make_settings(default_language="fr")
        self.assertRedirects(self.go("en"), "/en/", fetch_redirect_response=False)

    def test_language_cookie_still_wins(self):
        make_settings(default_language="en")
        self.client.cookies["django_language"] = "fr"
        self.assertRedirects(self.go("de"), "/fr/", fetch_redirect_response=False)

    @override_settings(INSTANCE_OVERRIDES={"default_language": "en"})
    def test_environment_wins_over_the_admin(self):
        make_settings(default_language="fr")
        self.assertRedirects(self.go("de"), "/en/", fetch_redirect_response=False)


class BootstrapInstanceCommandTests(TemporaryDataDir):
    def run_command(self, **env):
        keys = ("ADMIN_USERNAME", "ADMIN_PASSWORD", "ADMIN_EMAIL", "ADMIN_DISCORD_ID")
        import io
        from unittest import mock

        from django.core.management.base import OutputWrapper  # noqa: F401

        out = io.StringIO()
        with mock.patch.dict("os.environ", {k: "" for k in keys} | env):
            call_command("bootstrap_instance", stdout=out)
        return out.getvalue()

    def test_creates_the_administrator_from_the_environment(self):
        output = self.run_command(
            ADMIN_USERNAME="gm", ADMIN_PASSWORD="pw-1234", ADMIN_EMAIL="g@x.org"
        )
        user = User.objects.get(username="gm")
        self.assertTrue(user.is_superuser and user.check_password("pw-1234"))
        self.assertEqual(user.email, "g@x.org")
        self.assertTrue(get_instance_settings().setup_complete)
        self.assertIn("created", output)

    def test_is_idempotent(self):
        self.run_command(ADMIN_USERNAME="gm", ADMIN_PASSWORD="pw-1234")
        output = self.run_command(ADMIN_USERNAME="other", ADMIN_PASSWORD="pw-5678")
        self.assertEqual(User.objects.count(), 1)
        self.assertIn("already set up", output)

    def test_existing_administrator_marks_the_setup_done(self):
        User.objects.create_superuser("root", "r@example.com", "pw")
        self.run_command()
        self.assertIsNotNone(InstanceSettings.load().setup_completed_at)

    def test_links_the_administrator_to_their_discord_account(self):
        self.run_command(
            ADMIN_USERNAME="gm", ADMIN_PASSWORD="pw-1234", ADMIN_DISCORD_ID="42"
        )
        self.assertEqual(
            User.objects.get(username="gm").alloweddiscorduser.discord_id, "42"
        )

    def test_prints_the_token_when_nothing_is_provided(self):
        output = self.run_command()
        self.assertIn(get_setup_token(), output)
        self.assertIn("/setup/", output)
        self.assertFalse(User.objects.exists())
        self.assertFalse(get_instance_settings().setup_complete)

    def test_username_without_password_is_an_error(self):
        with self.assertRaises(CommandError):
            self.run_command(ADMIN_USERNAME="gm")


class FormStylesheetTests(SimpleTestCase):
    def test_every_form_class_set_from_python_is_defined_in_the_stylesheet(self):
        # Tailwind does not scan Python: a class missing from auth.css would just not be styled.
        css = (settings.BASE_DIR.parent / "frontend/styles/auth.css").read_text()
        for name in (INPUT_CLASS, FILE_CLASS, COLOR_CLASS):
            self.assertRegex(css, rf"\.{name}\b")
