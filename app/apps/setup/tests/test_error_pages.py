from allauth.core.ratelimit import respond_429
from allauth.socialaccount.helpers import render_authentication_error
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.backends.db import SessionStore
from django.template.loader import render_to_string
from django.test import Client, RequestFactory, override_settings
from django.urls import reverse

from setup.tests.utils import InstanceTestCase, make_settings


@override_settings(DEBUG=False, ROOT_URLCONF="setup.tests.error_urls")
class ErrorPageTests(InstanceTestCase):
    def setUp(self):
        make_settings(site_name="Mon monde", primary_color="#b91c1c")

    def assert_our_page(self, response, status, template):
        self.assertEqual(response.status_code, status)
        html = response.content.decode()
        self.assertIn(f'<p class="code">{status}</p>', html)
        self.assertTemplateUsed(response, template)
        self.assertTemplateUsed(response, "errors/layout.html")
        self.assertNotIn("SECRET-DETAIL", html)
        return html

    def request(self, path="/accounts/login/"):
        request = RequestFactory().get(path)
        request.user = AnonymousUser()
        request.session = SessionStore()
        request._messages = FallbackStorage(request)
        return request

    @override_settings(ALLOWED_HOSTS=["testserver"])
    def test_400(self):
        response = self.client.get("/", HTTP_HOST="evil.example")
        self.assert_our_page(response, 400, "400.html")

    def test_404_with_the_instance_identity_and_a_search_field(self):
        for url in ("/no/such/page/", "/missing/"):
            response = self.client.get(url, follow=True)
            html = self.assert_our_page(response, 404, "404.html")
            self.assertIn("Mon monde", html)
            self.assertIn("--accent: #b91c1c", html)
            self.assertIn('name="q"', html)

    def test_405_keeps_the_allow_header(self):
        response = self.client.post("/tags/")
        html = self.assert_our_page(response, 405, "405.html")
        self.assertEqual(response["Allow"], "GET")
        self.assertIn("Mon monde", html)

    def test_403_offers_to_sign_in_to_anonymous_visitors(self):
        make_settings(public_read=False)
        response = self.client.post("/calendar/")
        html = self.assert_our_page(response, 403, "403.html")
        self.assertIn(reverse("account_login") + "?next=", html)

    def test_403_csrf(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse("account_login"), {"login": "x"})
        self.assert_our_page(response, 403, "403_csrf.html")

    def test_429(self):
        response = respond_429(self.request())
        self.assertEqual(response.status_code, 429)
        self.assertIn('<p class="code">429</p>', response.content.decode())

    def test_failed_sign_in_with_discord(self):
        response = render_authentication_error(self.request(), "discord")
        self.assertEqual(response.status_code, 401)
        html = response.content.decode()
        self.assertIn('<p class="code">401</p>', html)
        self.assertIn(reverse("account_login"), html)

    def test_500(self):
        client = Client(raise_request_exception=False)
        with self.assertLogs("django.request", level="ERROR"):
            response = client.get("/boom/")
        self.assert_our_page(response, 500, "500.html")

    def test_500_needs_neither_the_database_nor_any_other_file(self):
        # Django renders it with no context, possibly because the database is down.
        with self.assertNumQueries(0):
            html = render_to_string("500.html")
        self.assertIn('<p class="code">500</p>', html)
        self.assertIn("<svg", html)
        for external in (
            "/static/",
            "/media/",
            "<link",
            "<script",
            "http://",
            "https://",
        ):
            self.assertNotIn(external, html)

    def test_a_signed_in_user_is_not_asked_to_sign_in(self):
        request = self.request()
        request.user = get_user_model().objects.create_user("gm", "g@x.org", "pw")
        html = render_to_string("403.html", request=request)
        self.assertNotIn(reverse("account_login"), html)
