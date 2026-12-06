import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.urls import reverse

from setup.tests.utils import InstanceTestCase, make_settings

User = get_user_model()
LOCMEM = "django.core.mail.backends.locmem.EmailBackend"


class PasswordResetTests(InstanceTestCase):
    def setUp(self):
        make_settings(site_name="Mon monde")
        self.user = User.objects.create_user("gm", "gm@example.org", "old-pw-1234-x")

    def test_the_link_appears_only_when_mail_can_be_sent(self):
        link = reverse("account_reset_password")
        self.assertNotContains(self.client.get(reverse("account_login")), link)
        with override_settings(EMAIL_CONFIGURED=True):
            self.assertContains(self.client.get(reverse("account_login")), link)

    @override_settings(EMAIL_CONFIGURED=True, EMAIL_BACKEND=LOCMEM)
    def test_the_whole_reset_flow(self):
        response = self.client.post(
            reverse("account_reset_password"), {"email": "gm@example.org"}
        )
        self.assertEqual(response.status_code, 302)
        (message,) = mail.outbox
        self.assertEqual(message.to, ["gm@example.org"])
        url = re.search(
            r"https?://[^\s]+/accounts/password/reset/key/[^\s]+", message.body
        )
        self.assertIsNotNone(url, message.body)

        # allauth swaps the key for a session one, then shows the form.
        page = self.client.get(url.group(0), follow=True)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'name="password1"')
        done = self.client.post(
            page.redirect_chain[-1][0],
            {"password1": "brand-new-pw-4321", "password2": "brand-new-pw-4321"},
        )
        self.assertEqual(done.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("brand-new-pw-4321"))
        self.client.logout()
        self.assertTrue(self.client.login(username="gm", password="brand-new-pw-4321"))

    @override_settings(EMAIL_CONFIGURED=True, EMAIL_BACKEND=LOCMEM)
    def test_an_unknown_address_gets_the_same_answer_and_no_reset_link(self):
        response = self.client.post(
            reverse("account_reset_password"), {"email": "nobody@example.org"}
        )
        self.assertEqual(response.status_code, 302)
        for message in mail.outbox:  # allauth may tell them there is no such account
            self.assertNotIn("/password/reset/key/", message.body)


class AllauthPagesLookTests(InstanceTestCase):
    """The pages that allauth renders with its own templates wear the instance's card."""

    def setUp(self):
        make_settings(site_name="Mon monde", primary_color="#aa3366")
        self.user = User.objects.create_user("gm", "gm@example.org", "pw-1234-xyz")

    def assert_card(self, response):
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("Mon monde", html)
        self.assertIn("auth.css", html)
        self.assertIn("rounded-2xl", html)
        self.assertNotIn("<strong>Menu:", html)
        return html

    def test_pages_without_a_login(self):
        for name in ("account_reset_password", "account_reset_password_done"):
            self.assert_card(self.client.get(reverse(name)))

    def test_pages_with_a_login(self):
        self.client.force_login(self.user)
        for name in (
            "account_change_password",
            "account_email",
        ):  # sign-out acts on GET
            with self.subTest(name):
                self.assert_card(self.client.get(reverse(name)))

    def test_the_form_uses_the_look_of_the_other_pages(self):
        html = self.assert_card(self.client.get(reverse("account_reset_password")))
        self.assertIn("field-control", html)
        self.assertIn("--accent: #aa3366", html)
        self.assertIn("background: var(--accent)", html)  # the submit button

    def test_signup_closed_page(self):
        response = self.client.get(reverse("account_signup"))
        html = self.assert_card(response)
        self.assertIn("Mon monde", html)
        make_settings(registration_mode="invite")
        self.assertContains(self.client.get(reverse("account_signup")), "invitation")
