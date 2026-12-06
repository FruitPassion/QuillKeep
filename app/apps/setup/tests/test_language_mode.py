from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse

from pages.models import Page
from setup.tests.test_setup import TemporaryDataDir
from setup.tests.utils import InstanceTestCase, MultilingualTestCase, make_settings


class OneLanguageTests(InstanceTestCase):
    """Multilingual module off (the default): one language, addresses without a prefix."""

    def setUp(self):
        make_settings(default_language="fr")
        self.page = Page.objects.create(title="Maren", slug="maren", content_md="Hi")
        self.child = Page.objects.create(
            title="Keep", slug="keep", parent=self.page, content_md="b"
        )

    def test_addresses_have_no_language(self):
        self.assertEqual(self.page.get_absolute_url(), "/maren/")
        self.assertEqual(self.child.get_absolute_url(), "/maren/keep/")
        self.assertEqual(self.client.get("/maren/keep/").status_code, 200)

    def test_the_site_speaks_the_language_of_the_instance(self):
        response = self.client.get("/maren/")
        self.assertEqual(response["Content-Language"], "fr")
        self.assertContains(response, '<html lang="fr"')

    def test_the_browser_and_the_cookie_are_ignored(self):
        self.client.cookies["django_language"] = "en"
        response = self.client.get("/maren/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(response["Content-Language"], "fr")
        self.assertNotIn("Accept-Language", response.get("Vary", ""))

    def test_the_admin_speaks_it_too(self):
        user = get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(user)
        response = self.client.get("/admin/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(response["Content-Language"], "fr")

    def test_an_old_address_with_a_language_is_sent_to_the_plain_one(self):
        response = self.client.get("/en/maren/keep/")
        self.assertRedirects(response, "/maren/keep/", status_code=301)
        self.assertEqual(response["X-Accel-Expires"], "0")
        self.assertIn("max-age=3600", response["Cache-Control"])

    def test_the_query_string_is_kept(self):
        response = self.client.get("/fr/search/?q=keep&x=1")
        self.assertRedirects(
            response,
            "/search/?q=keep&x=1",
            status_code=301,
            fetch_redirect_response=False,
        )

    def test_the_home_page_of_a_language(self):
        for old in ("/fr/", "/fr", "/en/"):
            with self.subTest(old):
                self.assertRedirects(
                    self.client.get(old),
                    "/",
                    status_code=301,
                    fetch_redirect_response=False,
                )

    def test_only_reading_is_redirected(self):
        self.assertEqual(self.client.post("/fr/search/").status_code, 404)

    def test_a_slug_that_only_starts_like_a_language_is_a_normal_page(self):
        Page.objects.create(title="Fiction", slug="fr-fiction", content_md="x")
        Page.objects.create(title="Frost", slug="frost", content_md="x")
        for url in ("/fr-fiction/", "/frost/"):
            with self.subTest(url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_the_language_menu_does_not_exist(self):
        self.assertEqual(self.client.get("/i18n/lang/en/").status_code, 404)

    def test_the_old_addresses_of_the_fixed_routes_are_redirected_too(self):
        response = self.client.get("/fr/accounts/login/")
        self.assertRedirects(
            response,
            "/accounts/login/",
            status_code=301,
            fetch_redirect_response=False,
        )


class ReservedSlugTests(InstanceTestCase):
    def test_a_root_page_cannot_take_what_the_site_uses(self):
        for slug in ("fr", "en", "admin", "accounts", "maps", "setup", "media"):
            with self.subTest(slug):
                page = Page(title="X", slug=slug, content_md="x")
                with self.assertRaises(ValidationError) as caught:
                    page.clean()
                self.assertIn("slug", caught.exception.message_dict)

    def test_a_child_page_can(self):
        parent = Page.objects.create(title="Region", slug="region", content_md="x")
        Page(title="X", slug="en", parent=parent, content_md="x").clean()


class SeveralLanguagesTests(MultilingualTestCase):
    """Multilingual module on: the addresses start with the language."""

    def setUp(self):
        super().setUp()
        make_settings(default_language="en")
        self.page = Page.objects.create(title="Maren", slug="maren", content_md="Hi")

    def test_addresses_have_a_language(self):
        self.assertEqual(self.page.get_absolute_url(), "/en/maren/")
        self.assertEqual(self.client.get("/fr/maren/").status_code, 200)
        self.assertEqual(self.client.get("/en/maren/").status_code, 200)

    def test_a_plain_address_goes_to_the_language_of_the_visitor(self):
        response = self.client.get("/maren/", HTTP_ACCEPT_LANGUAGE="fr")
        self.assertRedirects(
            response, "/fr/maren/", status_code=302, fetch_redirect_response=False
        )

    def test_the_instance_language_is_the_fallback(self):
        response = self.client.get("/maren/", HTTP_ACCEPT_LANGUAGE="de")
        self.assertRedirects(
            response, "/en/maren/", status_code=302, fetch_redirect_response=False
        )

    def test_the_prefix_wins(self):
        self.client.cookies["django_language"] = "en"
        response = self.client.get("/fr/maren/")
        self.assertEqual(response["Content-Language"], "fr")
        self.assertContains(response, '<html lang="fr"')

    def test_the_routes_without_a_language_stay_where_they_are(self):
        self.assertEqual(self.client.get(reverse("account_login")).status_code, 200)
        self.assertEqual(reverse("account_login"), "/accounts/login/")

    def test_the_admin_follows_the_cookie(self):
        user = get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(user)
        self.client.cookies["django_language"] = "fr"
        self.assertEqual(self.client.get("/admin/")["Content-Language"], "fr")

    def test_the_language_menu_works(self):
        response = self.client.get(reverse("switch-language", args=["fr"]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.cookies["django_language"].value, "fr")

    def test_a_private_wiki_sends_to_the_sign_in_page(self):
        make_settings(public_read=False)
        response = self.client.get("/en/maren/")
        self.assertRedirects(
            response,
            "/accounts/login/?next=%2Fen%2Fmaren%2F",
            fetch_redirect_response=False,
        )


class SetupLanguageTests(TemporaryDataDir):
    def test_the_screen_follows_the_browser_until_the_instance_is_set_up(self):
        response = self.client.get("/setup/", HTTP_ACCEPT_LANGUAGE="fr")
        self.assertEqual(response["Content-Language"], "fr")
        response = self.client.get("/setup/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(response["Content-Language"], "en")

    def test_a_cookie_chosen_in_the_first_step_is_kept(self):
        self.client.cookies["django_language"] = "fr"
        response = self.client.get("/setup/configure/", follow=True)
        self.assertEqual(response["Content-Language"], "fr")
