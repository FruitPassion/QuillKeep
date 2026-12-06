from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from pages.models import Page
from setup.tests.utils import MultilingualTestCase, make_settings


class PublicCacheTests(TestCase):
    """What the gateway may keep for everybody, and what it must never keep."""

    def setUp(self):
        make_settings()
        self.page = Page.objects.create(title="Maren", slug="maren", content_md="Hi")
        self.url = self.page.get_absolute_url()

    def test_a_page_for_a_visitor_may_be_shared(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        # 10 seconds, give or take a fifth (so that the pages do not all expire together)
        self.assertIn(int(response["X-Accel-Expires"]), range(8, 13))
        # No cookie in either direction: that is what makes it the same page for everybody.
        self.assertFalse(response.cookies)

    def test_no_csrf_token_in_a_public_page(self):
        # The language menu used to be a form with a CSRF token, different for each visitor.
        html = self.client.get(self.url).content.decode()
        self.assertNotIn("csrfmiddlewaretoken", html)

    def test_a_signed_in_visitor_is_never_shared(self):
        user = get_user_model().objects.create_user("reader", password="x")
        self.client.force_login(user)
        self.assertNotIn("X-Accel-Expires", self.client.get(self.url))

    def test_a_visitor_with_a_session_cookie_is_never_shared(self):
        self.client.cookies["sessionid"] = "anything"
        self.assertNotIn("X-Accel-Expires", self.client.get(self.url))

    def test_the_sign_in_page_is_never_shared(self):
        response = self.client.get(reverse("account_login"))
        self.assertNotIn("X-Accel-Expires", response)

    def test_only_reading_is_shared(self):
        self.assertNotIn("X-Accel-Expires", self.client.post(self.url))

    def test_a_redirect_is_not_shared(self):
        response = self.client.get("/fr/maren/")  # the old address, with a language
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["X-Accel-Expires"], "0")

    @override_settings(PUBLIC_CACHE_SECONDS=0)
    def test_can_be_turned_off(self):
        self.assertNotIn("X-Accel-Expires", self.client.get(self.url))


class LinksAndLanguageTests(MultilingualTestCase):
    def setUp(self):
        super().setUp()
        self.parent = Page.objects.create(title="Region", slug="region", content_md="a")
        self.page = Page.objects.create(
            title="Keep", slug="keep", parent=self.parent, content_md="b"
        )

    def test_the_address_of_a_page_leads_straight_to_it(self):
        url = self.page.get_absolute_url()
        self.assertRegex(url, r"^/[a-z]{2}/region/keep/$")
        self.assertEqual(self.client.get(url).status_code, 200)  # not a redirect

    def test_a_link_follows_the_language_in_use(self):
        from django.utils import translation

        with translation.override("en"):
            self.assertEqual(self.page.get_absolute_url(), "/en/region/keep/")
        with translation.override("fr"):
            self.assertEqual(self.page.get_absolute_url(), "/fr/region/keep/")

    def test_the_menu_changes_the_language_with_a_plain_link(self):
        response = self.client.get(
            reverse("switch-language", args=["en"]), {"next": "/fr/region/keep/"}
        )
        self.assertRedirects(
            response, "/en/region/keep/", fetch_redirect_response=False
        )
        self.assertEqual(response.cookies["django_language"].value, "en")

    def test_unknown_language(self):
        response = self.client.get(reverse("switch-language", args=["xx"]), follow=True)
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("django_language", response.cookies)

    def test_it_does_not_send_visitors_to_another_site(self):
        response = self.client.get(
            reverse("switch-language", args=["en"]), {"next": "https://evil.example/x"}
        )
        self.assertNotIn("evil.example", response["Location"])
