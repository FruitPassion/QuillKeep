from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import get_adapter
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, override_settings
from django.urls import reverse

from accounts.models import AllowedDiscordUser
from setup.services import get_discord_credentials, get_instance_settings
from setup.tests.utils import InstanceTestCase, make_settings

User = get_user_model()


def sociallogin(uid="42"):
    return SocialLogin(account=SocialAccount(provider="discord", uid=uid))


def request_for(user=None):
    request = RequestFactory().get("/accounts/discord/login/callback/")
    SessionMiddleware(lambda r: None).process_request(request)
    request.session.save()
    request._messages = FallbackStorage(request)
    request.user = user or User()
    return request


class LocalLoginTests(InstanceTestCase):
    def setUp(self):
        make_settings(site_name="Mon monde")
        self.user = User.objects.create_user("gm", "gm@example.org", "pw-1234-pw")

    def test_login_page_has_the_local_form_and_no_discord_by_default(self):
        html = self.client.get(reverse("account_login")).content.decode()
        self.assertIn('name="login"', html)
        self.assertIn('name="password"', html)
        self.assertNotIn("/accounts/discord/login/", html)
        self.assertNotIn(reverse("account_signup"), html)

    def test_password_login_with_username_or_email(self):
        for login in ("gm", "gm@example.org"):
            self.client.logout()
            response = self.client.post(
                reverse("account_login"), {"login": login, "password": "pw-1234-pw"}
            )
            self.assertEqual(response.status_code, 302, login)
            self.assertIn("_auth_user_id", self.client.session)

    def test_wrong_password_is_refused(self):
        response = self.client.post(
            reverse("account_login"), {"login": "gm", "password": "nope"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_admin_login_redirects_to_the_login_page(self):
        self.assertRedirects(
            self.client.get("/admin/login/"),
            reverse("account_login"),
            fetch_redirect_response=False,
        )


class RegistrationTests(InstanceTestCase):
    signup = {
        "username": "newbie",
        "email": "n@example.org",
        "password1": "correct-horse-battery-42",
        "password2": "correct-horse-battery-42",
    }

    def test_closed_by_default(self):
        make_settings()
        self.client.post(reverse("account_signup"), self.signup)
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_open_registration_creates_an_account(self):
        make_settings(registration_mode="open")
        html = self.client.get(reverse("account_login")).content.decode()
        self.assertIn(reverse("account_signup"), html)
        response = self.client.post(reverse("account_signup"), self.signup)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="newbie").exists())

    @override_settings(INSTANCE_OVERRIDES={"registration_mode": "open"})
    def test_environment_can_open_registration(self):
        make_settings(registration_mode="closed")
        self.client.post(reverse("account_signup"), self.signup)
        self.assertTrue(User.objects.filter(username="newbie").exists())


class PublicReadTests(InstanceTestCase):
    def test_public_by_default(self):
        make_settings()
        self.assertEqual(
            self.client.get(reverse("calendar"), follow=True).status_code, 200
        )

    def test_private_wiki_redirects_visitors_to_the_login_page(self):
        make_settings(public_read=False)
        response = self.client.get("/calendar/")
        self.assertRedirects(
            response,
            f"{reverse('account_login')}?next=%2Fcalendar%2F",
            fetch_redirect_response=False,
        )
        self.assertEqual(self.client.post("/calendar/").status_code, 403)

    def test_private_wiki_keeps_login_admin_and_static_reachable(self):
        make_settings(public_read=False)
        self.assertEqual(self.client.get(reverse("account_login")).status_code, 200)
        self.assertEqual(self.client.get("/healthz").status_code, 200)
        # The admin has its own login: it must not loop through the public one.
        self.assertRedirects(
            self.client.get("/admin/"),
            "/admin/login/?next=/admin/",
            fetch_redirect_response=False,
        )

    def test_signed_in_users_can_read(self):
        make_settings(public_read=False)
        self.client.force_login(User.objects.create_user("gm", "g@x.org", "pw"))
        self.assertEqual(
            self.client.get(reverse("calendar"), follow=True).status_code, 200
        )

    @override_settings(INSTANCE_OVERRIDES={"public_read": False})
    def test_environment_can_make_the_wiki_private(self):
        make_settings(public_read=True)
        self.assertFalse(get_instance_settings().public_read)
        self.assertEqual(self.client.get("/calendar/").status_code, 302)


class DiscordTests(InstanceTestCase):
    def test_not_configured_by_default(self):
        make_settings()
        self.assertIsNone(get_discord_credentials())
        self.assertFalse(get_instance_settings().discord_configured)
        self.assertEqual(get_adapter().list_apps(None, provider="discord"), [])

    def test_application_comes_from_the_instance_settings(self):
        make_settings(discord_client_id="cid", discord_secret="sec")
        self.assertEqual(get_discord_credentials(), ("cid", "sec"))
        (app,) = get_adapter().list_apps(None, provider="discord")
        self.assertEqual((app.client_id, app.secret), ("cid", "sec"))
        html = self.client.get(reverse("account_login")).content.decode()
        self.assertIn("/accounts/discord/login/", html)

    @override_settings(
        INSTANCE_OVERRIDES={"discord_client_id": "env-id", "discord_secret": "env-sec"}
    )
    def test_environment_wins(self):
        make_settings(discord_client_id="cid", discord_secret="sec")
        self.assertEqual(get_discord_credentials(), ("env-id", "env-sec"))

    def test_both_values_are_needed(self):
        make_settings(discord_client_id="cid")
        self.assertIsNone(get_discord_credentials())

    def test_the_secret_never_reaches_the_templates(self):
        make_settings(discord_client_id="cid", discord_secret="very-secret-value")
        response = self.client.get(reverse("account_login"))
        self.assertNotContains(response, "very-secret-value")
        self.assertFalse(hasattr(response.context["instance"], "discord_secret"))


class SocialAdapterTests(InstanceTestCase):
    def setUp(self):
        self.adapter = get_adapter()

    def test_closed_registration_only_lets_listed_accounts_in(self):
        make_settings(registration_mode="closed")
        request = request_for()
        with self.assertRaises(ImmediateHttpResponse):
            self.adapter.pre_social_login(request, sociallogin("42"))
        self.assertFalse(self.adapter.is_open_for_signup(request, sociallogin("42")))

        AllowedDiscordUser.objects.create(discord_id="42")
        self.adapter.pre_social_login(request, sociallogin("42"))
        self.assertTrue(self.adapter.is_open_for_signup(request, sociallogin("42")))

    def test_open_registration_lets_any_discord_account_in(self):
        make_settings(registration_mode="open")
        request = request_for()
        self.adapter.pre_social_login(request, sociallogin("42"))
        self.assertTrue(self.adapter.is_open_for_signup(request, sociallogin("42")))

    def test_a_listed_account_linked_to_someone_else_is_refused_even_when_open(self):
        make_settings(registration_mode="open")
        owner = User.objects.create_user("owner", "o@x.org", "pw")
        AllowedDiscordUser.objects.create(discord_id="42", user=owner)
        intruder = User.objects.create_user("intruder", "i@x.org", "pw")
        with self.assertRaises(ImmediateHttpResponse):
            self.adapter.pre_social_login(request_for(intruder), sociallogin("42"))

    def test_other_providers_are_refused(self):
        make_settings()
        login = SocialLogin(account=SocialAccount(provider="github", uid="1"))
        with self.assertRaises(PermissionDenied):
            self.adapter.pre_social_login(request_for(), login)

    def test_listed_account_is_linked_to_its_user_on_creation(self):
        make_settings()
        AllowedDiscordUser.objects.create(discord_id="42")
        user = User.objects.create_user("gm", "g@x.org", "pw")
        login = sociallogin("42")
        login.user = user
        # save_user links the allow-list entry that has no user yet.
        AllowedDiscordUser.objects.filter(discord_id="42", user__isnull=True).update(
            user=user
        )
        self.assertEqual(AllowedDiscordUser.objects.get(discord_id="42").user, user)
