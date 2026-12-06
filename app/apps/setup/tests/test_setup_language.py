from unittest import mock

from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse

from setup.languages import (
    browser_language,
    detect_setup_language,
    server_language,
)
from setup.tests.test_setup import TemporaryDataDir
from setup.tests.utils import InstanceTestCase, MultilingualTestCase


def request_with(accept=None, cookie=None):
    headers = {"HTTP_ACCEPT_LANGUAGE": accept} if accept else {}
    request = RequestFactory().get("/setup/", **headers)
    if cookie:
        request.COOKIES["django_language"] = cookie
    return request


class ServerLanguageTests(SimpleTestCase):
    def test_reads_the_locale_variables(self):
        self.assertEqual(server_language({"LANG": "fr_FR.UTF-8"}), "fr")
        self.assertEqual(server_language({"LC_ALL": "en_US@euro"}), "en")

    def test_container_defaults_name_no_language(self):
        for value in ("C", "C.UTF-8", "POSIX", ""):
            self.assertIsNone(server_language({"LANG": value}), value)
        self.assertIsNone(server_language({}))

    def test_an_unavailable_language_is_not_proposed(self):
        self.assertIsNone(server_language({"LANG": "de_DE.UTF-8"}))

    def test_language_may_be_a_list_and_comes_first(self):
        self.assertEqual(
            server_language({"LANGUAGE": "de:fr_FR:en", "LANG": "en_US.UTF-8"}), "fr"
        )

    def test_next_variable_is_read_when_the_first_one_is_unusable(self):
        self.assertEqual(server_language({"LC_ALL": "C", "LANG": "fr_FR.UTF-8"}), "fr")


class BrowserLanguageTests(SimpleTestCase):
    def test_first_available_language_by_preference(self):
        request = request_with("de, fr-CA;q=0.8, en;q=0.5")
        self.assertEqual(browser_language(request), "fr")

    def test_nothing_available(self):
        self.assertIsNone(browser_language(request_with("de, ja;q=0.5, *;q=0.1")))
        self.assertIsNone(browser_language(request_with()))


@override_settings(INSTANCE_OVERRIDES={})
class DetectSetupLanguageTests(SimpleTestCase):
    def detect(self, request, **environ):
        with mock.patch.dict("os.environ", environ, clear=True):
            return detect_setup_language(request)

    def test_browser_then_server_then_english(self):
        self.assertEqual(self.detect(request_with("fr"), LANG="en_US.UTF-8"), "fr")
        self.assertEqual(self.detect(request_with("de"), LANG="fr_FR.UTF-8"), "fr")
        self.assertEqual(self.detect(request_with("de"), LANG="C.UTF-8"), "en")
        self.assertEqual(self.detect(request_with()), "en")

    def test_language_chosen_on_this_browser_comes_before_the_browser(self):
        request = request_with("fr", cookie="en")
        self.assertEqual(self.detect(request), "en")

    def test_unknown_cookie_is_ignored(self):
        self.assertEqual(self.detect(request_with("fr", cookie="xx")), "fr")

    @override_settings(INSTANCE_OVERRIDES={"default_language": "fr"})
    def test_the_environment_comes_first(self):
        self.assertEqual(self.detect(request_with("en", cookie="en")), "fr")


class WelcomeScreenLanguageTests(TemporaryDataDir):
    url = "/setup/"

    def test_proposes_the_language_of_the_browser(self):
        response = self.client.get(self.url, HTTP_ACCEPT_LANGUAGE="fr-FR,fr;q=0.9")
        self.assertEqual(response.context["form"]["language"].value(), "fr")

    def test_proposes_english_when_nothing_matches(self):
        with mock.patch.dict("os.environ", {"LANG": "C.UTF-8"}, clear=True):
            response = self.client.get(self.url, HTTP_ACCEPT_LANGUAGE="de")
        self.assertEqual(response.context["form"]["language"].value(), "en")

    @override_settings(INSTANCE_OVERRIDES={"default_language": "fr"})
    def test_language_forced_by_the_environment_is_locked(self):
        response = self.client.get(self.url, HTTP_ACCEPT_LANGUAGE="en")
        field = response.context["form"]["language"]
        self.assertEqual(field.value(), "fr")
        self.assertTrue(field.field.disabled)


class BootstrapLanguageTests(InstanceTestCase):
    def run_bootstrap(self, **environ):
        from django.core.management import call_command

        env = {"ADMIN_USERNAME": "gm", "ADMIN_PASSWORD": "pw-1234", **environ}
        with mock.patch.dict("os.environ", env, clear=True):
            call_command("bootstrap_instance", stdout=mock.MagicMock())

    def test_uses_the_language_of_the_server(self):
        from setup.models import InstanceSettings

        self.run_bootstrap(LANG="fr_FR.UTF-8")
        self.assertEqual(InstanceSettings.load().default_language, "fr")

    def test_defaults_to_english(self):
        from setup.models import InstanceSettings

        self.run_bootstrap(LANG="C.UTF-8")
        self.assertEqual(InstanceSettings.load().default_language, "en")


class SwitchLanguageFromAnotherLanguageTests(MultilingualTestCase):
    def test_translates_the_address_whatever_language_the_request_runs_in(self):
        from setup.tests.utils import make_settings

        make_settings(default_language="en")  # the module stays on
        # The cookie says "en" but the address is French: the prefix must be swapped regardless.
        self.client.cookies["django_language"] = "en"
        response = self.client.get(
            reverse("switch-language", args=["en"]) + "?next=/fr/calendar/"
        )
        self.assertEqual(response["Location"], "/en/calendar/")
