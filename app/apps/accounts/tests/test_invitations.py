from datetime import timedelta
from unittest.mock import patch

from allauth.core.context import request_context
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import get_adapter as get_social_adapter
from allauth.socialaccount.internal.flows.login import complete_login
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.invitations import SESSION_KEY
from accounts.models import AllowedDiscordUser, Invitation
from setup.tests.utils import InstanceTestCase, make_settings

User = get_user_model()

SIGNUP = {
    "username": "newbie",
    "email": "n@example.org",
    "password1": "correct-horse-battery-42",
    "password2": "correct-horse-battery-42",
}


class InvitationModelTests(InstanceTestCase):
    def test_a_new_invitation_is_valid_for_a_week(self):
        invitation = Invitation.objects.create(note="Ana")
        self.assertTrue(invitation.is_valid)
        self.assertEqual(
            (invitation.expires_at - timezone.now()).days, 6
        )  # 7 days minus a moment
        self.assertGreaterEqual(len(invitation.token), 24)
        self.assertNotEqual(invitation.token, Invitation.objects.create().token)

    def test_expired_and_used_ones_are_not_valid(self):
        old = Invitation.objects.create(expires_at=timezone.now() - timedelta(days=1))
        used = Invitation.objects.create(used_at=timezone.now())
        fresh = Invitation.objects.create()
        self.assertEqual(list(Invitation.objects.valid()), [fresh])
        self.assertFalse(old.is_valid or used.is_valid)

    def test_it_can_be_claimed_only_once(self):
        invitation = Invitation.objects.create()
        self.assertTrue(Invitation.claim(invitation.token))
        self.assertFalse(Invitation.claim(invitation.token))
        self.assertFalse(Invitation.claim("unknown"))


class InvitedSignupTests(InstanceTestCase):
    def setUp(self):
        make_settings(registration_mode="invite")
        self.invitation = Invitation.objects.create(note="Ana")
        self.link = reverse("invitation_accept", args=[self.invitation.token])

    def signup(self):
        return self.client.post(reverse("account_signup"), SIGNUP)

    def test_without_an_invitation_nobody_can_sign_up(self):
        response = self.client.get(reverse("account_signup"))
        self.assertTemplateUsed(response, "account/signup_closed.html")
        self.signup()
        self.assertFalse(User.objects.filter(username="newbie").exists())
        self.assertNotIn(
            reverse("account_signup"),
            self.client.get(reverse("account_login")).content.decode(),
        )

    def test_the_link_opens_the_signup_and_is_used_up_by_it(self):
        self.assertRedirects(
            self.client.get(self.link),
            reverse("account_signup"),
            fetch_redirect_response=False,
        )
        self.assertContains(
            self.client.get(reverse("account_signup")), 'name="username"'
        )
        self.assertEqual(self.signup().status_code, 302)
        user = User.objects.get(username="newbie")
        self.invitation.refresh_from_db()
        self.assertEqual(self.invitation.used_by, user)
        self.assertIsNotNone(self.invitation.used_at)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_the_signup_page_offers_discord_when_it_is_configured(self):
        make_settings(discord_client_id="cid", discord_secret="sec")
        self.client.get(self.link)
        html = self.client.get(reverse("account_signup")).content.decode()
        self.assertIn("/accounts/discord/login/", html)

    def test_the_link_works_once(self):
        self.client.get(self.link)
        self.signup()
        self.client.logout()
        response = self.client.get(self.link)
        self.assertEqual(response.status_code, 410)
        self.assertTemplateUsed(response, "account/invitation_invalid.html")

    def test_two_people_with_the_same_link_do_not_both_get_in(self):
        other = self.client_class()
        self.client.get(self.link)
        other.get(self.link)
        self.assertEqual(self.signup().status_code, 302)
        late = {**SIGNUP, "username": "late", "email": "l@example.org"}
        # Once the link is used up, the sign-up is closed again...
        response = other.post(reverse("account_signup"), late)
        self.assertTemplateUsed(response, "account/signup_closed.html")
        # ...and if both got past that check together, the claim still lets only one through.
        with patch("accounts.adapters.has_valid_invitation", return_value=True):
            response = other.post(reverse("account_signup"), late)
        self.assertEqual(response.status_code, 410)
        self.assertFalse(User.objects.filter(username="late").exists())

    def test_expired_and_unknown_links_are_refused(self):
        self.invitation.expires_at = timezone.now() - timedelta(minutes=1)
        self.invitation.save()
        for token in (self.invitation.token, "nope"):
            response = self.client.get(reverse("invitation_accept", args=[token]))
            self.assertEqual(response.status_code, 410)
        self.signup()
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_a_link_that_expires_after_being_opened_does_not_work(self):
        self.client.get(self.link)
        Invitation.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        self.signup()
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_the_link_is_reachable_on_a_private_wiki(self):
        make_settings(public_read=False)
        self.assertEqual(self.client.get(self.link).status_code, 302)
        self.assertEqual(
            self.client.get(self.link)["Location"], reverse("account_signup")
        )

    def test_links_do_nothing_when_registration_is_closed(self):
        make_settings(registration_mode="closed")
        self.client.get(self.link)
        self.signup()
        self.assertFalse(User.objects.filter(username="newbie").exists())
        self.invitation.refresh_from_db()
        self.assertIsNone(self.invitation.used_at)

    @override_settings(INSTANCE_OVERRIDES={"registration_mode": "invite"})
    def test_the_environment_can_choose_it(self):
        make_settings(registration_mode="closed")
        self.client.get(self.link)
        self.assertEqual(self.signup().status_code, 302)


class InvitedDiscordTests(InstanceTestCase):
    def setUp(self):
        make_settings(registration_mode="invite")
        self.invitation = Invitation.objects.create()
        self.adapter = get_social_adapter()

    def request(self, invited=False):
        request = RequestFactory().get("/accounts/discord/login/callback/")
        SessionMiddleware(lambda r: None).process_request(request)
        request.session.save()
        request._messages = FallbackStorage(request)
        request.user = AnonymousUser()
        if invited:
            request.session[SESSION_KEY] = self.invitation.token
        return request

    def login(self, uid="42"):
        user = User(username=f"discord{uid}")
        return SocialLogin(
            user=user, account=SocialAccount(provider="discord", uid=uid)
        )

    def test_an_unknown_account_needs_an_invitation(self):
        request = self.request()
        self.assertFalse(self.adapter.is_open_for_signup(request, self.login()))
        with self.assertRaises(ImmediateHttpResponse):
            self.adapter.pre_social_login(request, self.login())

    def test_with_an_invitation_the_account_is_created_then_allowed_to_come_back(self):
        request = self.request(invited=True)
        self.assertTrue(self.adapter.is_open_for_signup(request, self.login()))
        self.adapter.pre_social_login(request, self.login())
        user = self.adapter.save_user(request, self.login())
        self.invitation.refresh_from_db()
        self.assertEqual(self.invitation.used_by, user)
        allowed = AllowedDiscordUser.objects.get(discord_id="42")
        self.assertEqual(allowed.user, user)
        # Next time: no invitation, the allowed list lets them in.
        later = self.request()
        self.assertTrue(self.adapter.is_open_for_signup(later, self.login()))
        self.adapter.pre_social_login(later, self.login())

    def test_an_invitation_used_meanwhile_stops_the_signup(self):
        request = self.request(invited=True)
        Invitation.claim(self.invitation.token)
        with self.assertRaises(ImmediateHttpResponse):
            self.adapter.save_user(request, self.login())
        self.assertFalse(User.objects.filter(username="discord42").exists())

    def test_an_allowed_account_needs_no_invitation(self):
        AllowedDiscordUser.objects.create(discord_id="7")
        request = self.request()
        self.assertTrue(self.adapter.is_open_for_signup(request, self.login("7")))
        self.adapter.save_user(request, self.login("7"))
        self.invitation.refresh_from_db()
        self.assertIsNone(self.invitation.used_at)

    def test_a_listed_account_signs_in_as_its_user_the_first_time(self):
        # As the setup screen and ADMIN_DISCORD_ID leave it: listed, linked, never used.
        make_settings(
            registration_mode="invite", discord_client_id="cid", discord_secret="sec"
        )
        admin = User.objects.create_user("admin")
        AllowedDiscordUser.objects.create(discord_id="7", user=admin)
        request = self.request()
        with request_context(request):
            login = self.login("7")
            login.provider = login.account.get_provider()
            response = complete_login(request, login)
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("signup", response.url)
        self.assertEqual(request.user, admin)
        self.assertEqual(SocialAccount.objects.get(uid="7").user, admin)
        self.assertEqual(User.objects.count(), 1)


class InvitationAdminTests(InstanceTestCase):
    def setUp(self):
        make_settings(registration_mode="invite")
        self.admin = User.objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(self.admin)

    def test_creating_one_shows_its_link(self):
        response = self.client.post(
            reverse("admin:accounts_invitation_add"),
            {"note": "Ana", "expires_at_0": "2099-01-01", "expires_at_1": "12:00:00"},
            follow=True,
        )
        invitation = Invitation.objects.get()
        self.assertEqual(invitation.created_by, self.admin)
        link = reverse("invitation_accept", args=[invitation.token])
        self.assertContains(response, link)

    def test_it_is_in_the_menu_and_lists_its_state(self):
        Invitation.objects.create(note="Ana")
        Invitation.objects.create(note="Bob", used_at=timezone.now())
        Invitation.objects.create(
            note="Cy", expires_at=timezone.now() - timedelta(days=1)
        )
        html = self.client.get(
            reverse("admin:accounts_invitation_changelist")
        ).content.decode()
        for expected in ("Ana", "Bob", "Cy"):
            self.assertIn(expected, html)
        menu = self.client.get(reverse("admin:index")).content.decode()
        self.assertIn(reverse("admin:accounts_invitation_changelist"), menu)


class InvitationsOnlyInTheirModeTests(InstanceTestCase):
    """Closed or open registration: nothing about invitations shows up (the data stays)."""

    def setUp(self):
        make_settings(registration_mode="invite")
        self.admin = User.objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(self.admin)
        self.invitation = Invitation.objects.create(note="Ana")
        self.urls = (
            reverse("admin:accounts_invitation_changelist"),
            reverse("admin:accounts_invitation_add"),
            reverse("admin:accounts_invitation_change", args=[self.invitation.pk]),
        )

    def switch(self, mode):
        make_settings(registration_mode=mode)

    def test_present_in_invite_mode(self):
        for url in self.urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertContains(self.client.get(reverse("admin:index")), self.urls[0])

    def test_gone_otherwise(self):
        for mode in ("closed", "open"):
            self.switch(mode)
            for url in self.urls:
                self.assertEqual(self.client.get(url).status_code, 403, (mode, url))
            self.assertNotContains(
                self.client.get(reverse("admin:index")), self.urls[0]
            )
            search = self.client.get(reverse("admin:search"), {"s": "ana"})
            self.assertNotContains(search, "Ana")

    def test_data_comes_back_with_the_mode(self):
        self.switch("closed")
        self.switch("invite")
        self.assertContains(self.client.get(self.urls[0]), "Ana")

    def test_the_link_does_nothing_outside_the_mode(self):
        link = reverse("invitation_accept", args=[self.invitation.token])
        for mode in ("closed", "open"):
            self.switch(mode)
            response = self.client.get(link)
            self.assertEqual(response.status_code, 410, mode)
            self.assertNotIn(SESSION_KEY, self.client.session)
        self.invitation.refresh_from_db()
        self.assertIsNone(self.invitation.used_at)

    def permission_choices(self):
        response = self.client.get(reverse("admin:auth_group_add"))
        field = response.context["adminform"].form.fields["permissions"]
        return {p.codename for p in field.queryset}

    def test_permissions_leave_the_picker(self):
        self.assertIn("add_invitation", self.permission_choices())
        self.switch("closed")
        self.assertNotIn("add_invitation", self.permission_choices())
        self.assertIn("add_alloweddiscorduser", self.permission_choices())

    def test_a_granted_permission_survives_saving_outside_the_mode(self):
        from django.contrib.auth.models import Group, Permission

        group = Group.objects.create(name="Staff")
        group.permissions.add(Permission.objects.get(codename="view_invitation"))
        self.switch("closed")
        response = self.client.post(
            reverse("admin:auth_group_change", args=[group.pk]), {"name": "Staff"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(group.permissions.filter(codename="view_invitation").exists())

    def test_history_leaves_out_invitations(self):
        from django.contrib.admin.models import ADDITION, LogEntry

        # The history shows the string of the object: that is what must not show up.
        self.invitation.note = "Secret invitation"
        self.invitation.save()
        LogEntry.objects.log_actions(
            user_id=self.admin.pk,
            queryset=[self.invitation],
            action_flag=ADDITION,
            single_object=True,
        )
        self.assertContains(
            self.client.get(reverse("admin:index")), "Secret invitation"
        )
        self.switch("closed")
        self.assertNotContains(
            self.client.get(reverse("admin:index")), "Secret invitation"
        )
