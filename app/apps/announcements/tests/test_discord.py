import urllib.error
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from announcements import discord
from announcements.models import DiscordWebhook, is_discord_webhook
from campaigns.models import Campaign, Session
from pages.models import Page
from setup.services import get_instance_settings
from setup.tests.utils import InstanceTestCase, make_settings

REAL_DISPATCH = discord.dispatch  # before the tests replace it
URL = "https://discord.com/api/webhooks/123456/abc-DEF_token"
OTHER = "https://discord.com/api/webhooks/777/zzz"


class Base(InstanceTestCase):
    def setUp(self):
        make_settings(announcements_enabled=True, site_name="The Table")
        self.user = get_user_model().objects.create_superuser("root", "r@e.com", "pw")
        self.client.force_login(self.user)
        self.sent = []
        patches = [
            mock.patch.object(
                discord, "_post", lambda url, body: self.sent.append((url, body))
            ),
            mock.patch.object(discord, "dispatch", lambda job: job()),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def hook(self, url=URL, **fields):
        fields.setdefault("name", "Channel")
        return DiscordWebhook.objects.create(url=url, **fields)

    def page_data(self, **extra):
        data = {
            "title": "The Harbor",
            "slug": "harbor",
            "type": "place",
            "visibility": "public",
            "is_published": "on",
            "show_in_nav": "on",
            "content_md": "Ships come and go in the harbor.",
            "relations_out-TOTAL_FORMS": "0",
            "relations_out-INITIAL_FORMS": "0",
            "relations_out-MIN_NUM_FORMS": "0",
            "relations_out-MAX_NUM_FORMS": "1000",
        }
        data.update(extra)
        return data

    def add_page(self, **extra):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("admin:pages_page_add"), self.page_data(**extra)
            )
        self.assertEqual(
            response.status_code, 302, getattr(response, "context_data", "")
        )

    def change_page(self, page, **extra):
        url = reverse("admin:pages_page_change", args=[page.pk])
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(url, self.page_data(**extra))
        self.assertEqual(response.status_code, 302)

    def session_data(self, campaign, **extra):
        data = {
            "campaign": campaign.pk,
            "title": "The meeting",
            "content_md": "The party meets the king.",
        }
        data.update(extra)
        return data

    def add_session(self, campaign, **extra):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("admin:campaigns_session_add"),
                self.session_data(campaign, **extra),
            )
        self.assertEqual(response.status_code, 302)

    def embed(self, index=0):
        return self.sent[index][1]["embeds"][0]


class AddressTests(InstanceTestCase):
    def test_only_a_discord_webhook_is_accepted(self):
        for url in (
            URL,
            "https://discordapp.com/api/webhooks/1/a",
            "https://canary.discord.com/api/v10/webhooks/1/a-b_c",
        ):
            self.assertTrue(is_discord_webhook(url), url)
        for url in (
            "",
            "http://discord.com/api/webhooks/1/a",
            "https://evil.example/api/webhooks/1/a",
            "https://discord.com.evil.example/api/webhooks/1/a",
            "https://discord.com@evil.example/api/webhooks/1/a",
            "https://user@discord.com/api/webhooks/1/a",
            "https://discord.com:8443/api/webhooks/1/a",
            "https://discord.com/api/webhooks/1/a?x=1",
            "https://discord.com/api/webhooks/1/a#x",
            "https://discord.com/x",
            "https://discord.com/api/webhooks/abc/a",
            "https://127.0.0.1/api/webhooks/1/a",
            "https://discord.com/api/webhooks/1/a/../../x",
        ):
            self.assertFalse(is_discord_webhook(url), url)

    def test_the_model_refuses_another_address(self):
        hook = DiscordWebhook(name="x", url="https://evil.example/api/webhooks/1/a")
        with self.assertRaises(ValidationError):
            hook.full_clean()

    def test_an_address_written_straight_in_the_database_is_not_called(self):
        with self.assertRaises(ValueError):
            discord._post("https://evil.example/api/webhooks/1/a", {})

    def test_the_masked_address_has_no_secret(self):
        hook = DiscordWebhook(name="x", url=URL)
        self.assertEqual(hook.masked_url, "discord.com/…/123456")
        self.assertNotIn("abc-DEF", hook.masked_url)


class AdminTests(Base):
    def test_the_address_is_not_shown_back_and_an_empty_one_keeps_it(self):
        hook = self.hook()
        url = reverse("admin:announcements_discordwebhook_change", args=[hook.pk])
        html = self.client.get(url).content.decode()
        self.assertNotIn("abc-DEF_token", html)
        self.assertNotIn(
            "abc-DEF_token",
            self.client.get(
                reverse("admin:announcements_discordwebhook_changelist")
            ).content.decode(),
        )
        data = {
            "name": "Renamed",
            "url": "",
            "announce_new_pages": "on",
            "is_active": "on",
        }
        self.assertEqual(self.client.post(url, data).status_code, 302)
        hook.refresh_from_db()
        self.assertEqual((hook.name, hook.url), ("Renamed", URL))
        data["url"] = OTHER
        self.client.post(url, data)
        hook.refresh_from_db()
        self.assertEqual(hook.url, OTHER)

    def test_the_form_refuses_a_foreign_address(self):
        response = self.client.post(
            reverse("admin:announcements_discordwebhook_add"),
            {
                "name": "Bad",
                "url": "https://evil.example/api/webhooks/1/a",
                "is_active": "on",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(DiscordWebhook.objects.count(), 0)

    def test_the_test_message_goes_to_the_webhook(self):
        hook = self.hook()
        url = reverse("admin:announcements_discordwebhook_send_test", args=[hook.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.sent[0][0], URL)
        self.assertEqual(self.sent[0][1]["allowed_mentions"], {"parse": []})


class PageTests(Base):
    def test_a_new_public_page_is_announced_with_a_link_and_an_excerpt(self):
        self.hook()
        self.add_page()
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0][0], URL)
        embed = self.embed()
        self.assertEqual(embed["title"], "The Harbor")
        self.assertEqual(embed["description"], "Ships come and go in the harbor.")
        self.assertTrue(embed["url"].endswith("/harbor/"), embed["url"])
        self.assertTrue(embed["url"].startswith("http"))
        self.assertIn("New page", embed["footer"]["text"])
        body = self.sent[0][1]
        self.assertEqual(
            (body["username"], body["allowed_mentions"]), ("The Table", {"parse": []})
        )

    def test_the_text_of_a_gm_note_is_never_sent(self):
        self.hook()
        self.add_page(
            content_md="Seen by all.\n\n:::gm Secret\nThe king is a lich.\n:::\n"
        )
        self.assertEqual(len(self.sent), 1)
        sent = repr(self.sent)
        self.assertNotIn("lich", sent)
        self.assertNotIn("Secret", sent)
        self.assertIn("Seen by all", sent)

    def test_what_the_visitors_cannot_read_is_not_announced(self):
        self.hook()
        self.add_page(visibility="private")
        self.add_page(slug="g", title="G", visibility="groups")
        self.add_page(slug="d", title="D", is_published="")
        draft = Page.objects.get(slug="d")
        self.add_page(slug="child", title="Child", parent=draft.pk)
        self.assertEqual(self.sent, [])

    def test_a_page_that_becomes_public_is_announced_as_new(self):
        self.hook()
        self.add_page(visibility="private")
        page = Page.objects.get(slug="harbor")
        self.change_page(page, visibility="public")
        self.assertEqual(len(self.sent), 1)
        self.assertIn("New page", self.embed()["footer"]["text"])

    def test_a_change_is_announced_only_if_the_webhook_wants_changes(self):
        hook = self.hook(announce_page_changes=False)
        self.add_page()
        page = Page.objects.get(slug="harbor")
        self.sent.clear()
        self.change_page(page, content_md="A new quay opens in the harbor.")
        self.assertEqual(self.sent, [])
        hook.announce_page_changes = True
        hook.save()
        self.change_page(page, content_md="Another quay opens in the harbor.")
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Page updated", self.embed()["footer"]["text"])

    def test_a_new_webhook_announces_changes_unless_told_not_to(self):
        self.assertTrue(DiscordWebhook().announce_page_changes)

    def test_a_change_of_a_gm_note_or_of_an_invisible_field_says_nothing(self):
        self.hook()
        self.add_page(content_md="Seen.\n\n:::gm\nOld secret.\n:::\n")
        page = Page.objects.get(slug="harbor")
        self.sent.clear()
        self.change_page(page, content_md="Seen.\n\n:::gm\nNew secret.\n:::\n")
        self.change_page(
            page, content_md="Seen.\n\n:::gm\nNew secret.\n:::\n", type="item"
        )
        self.assertEqual(self.sent, [])

    def test_the_box_do_not_announce(self):
        self.hook()
        self.add_page(skip_announcement="on")
        self.assertEqual(self.sent, [])
        html = self.client.get(reverse("admin:pages_page_add")).content.decode()
        self.assertIn('name="skip_announcement"', html)

    def test_the_box_is_absent_without_a_webhook_or_with_the_module_off(self):
        html = self.client.get(reverse("admin:pages_page_add")).content.decode()
        self.assertNotIn("skip_announcement", html)
        self.hook()
        make_settings(announcements_enabled=False)
        html = self.client.get(reverse("admin:pages_page_add")).content.decode()
        self.assertNotIn("skip_announcement", html)

    def test_nothing_is_sent_while_the_module_is_off(self):
        self.hook()
        make_settings(announcements_enabled=False)
        self.add_page()
        self.assertEqual(self.sent, [])

    def test_an_inactive_webhook_and_a_webhook_without_new_pages_get_nothing(self):
        self.hook(is_active=False)
        self.hook(url=OTHER, announce_new_pages=False)
        self.add_page()
        self.assertEqual(self.sent, [])

    def test_nobody_is_mentioned_and_a_long_text_is_cut(self):
        self.hook()
        self.add_page(
            title="@everyone " + "x" * 150, content_md="@here " + "word " * 200
        )
        body = self.sent[0][1]
        self.assertEqual(body["allowed_mentions"], {"parse": []})
        self.assertLessEqual(len(body["embeds"][0]["description"]), 300)
        self.assertTrue(body["embeds"][0]["description"].endswith("…"))

    def test_a_title_longer_than_discord_allows_is_cut(self):
        page = Page.objects.create(title="T", slug="t", content_md="x")
        body = discord.message_for(
            page, discord.NEW, discord.Seen("t" * 500, "text", True)
        )
        self.assertEqual(len(body["embeds"][0]["title"]), 256)


class SessionTests(Base):
    def setUp(self):
        super().setUp()
        self.public = Campaign.objects.create(title="Open Road", slug="open")
        self.private = Campaign.objects.create(
            title="Hidden Road", slug="hidden", visibility="private"
        )

    def test_a_session_goes_to_the_webhook_of_its_campaign_whatever_its_visibility(
        self,
    ):
        self.hook(campaign=self.private, name="Hidden table")
        self.hook(url=OTHER, campaign=self.public, name="Open table")
        self.add_session(self.private)
        self.assertEqual([url for url, _body in self.sent], [URL])
        self.assertIn("Hidden Road", self.embed()["footer"]["text"])
        self.assertTrue(
            self.embed()["url"].endswith("/campaigns/hidden/session/1/")
            or "/session/" in self.embed()["url"]
        )

    def test_a_general_webhook_only_gets_the_sessions_of_public_campaigns(self):
        self.hook()
        self.add_session(self.private)
        self.assertEqual(self.sent, [])
        self.add_session(self.public)
        self.assertEqual(len(self.sent), 1)

    def test_a_change_of_a_session_is_announced(self):
        self.hook()
        self.add_session(self.public)
        session = Session.objects.get()
        self.sent.clear()
        url = reverse("admin:campaigns_session_change", args=[session.pk])
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                url, self.session_data(self.public, content_md="The party flees.")
            )
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Session updated", self.embed()["footer"]["text"])
        self.sent.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                url, self.session_data(self.public, content_md="The party flees.")
            )
        self.assertEqual(self.sent, [])

    def test_the_box_and_the_module_of_campaigns(self):
        self.hook()
        self.add_session(self.public, skip_announcement="on")
        self.assertEqual(self.sent, [])
        make_settings(announcements_enabled=True, campaigns_enabled=False)
        self.assertFalse(
            discord.announce(Session(campaign=self.public, title="x"), created=True)
        )
        self.assertEqual(self.sent, [])

    def test_a_webhook_that_does_not_want_sessions_gets_none(self):
        self.hook(announce_sessions=False)
        self.add_session(self.public)
        self.assertEqual(self.sent, [])


class SendingTests(Base):
    def test_a_failure_of_discord_never_breaks_the_save(self):
        self.hook()
        with mock.patch.object(
            discord, "_post", side_effect=urllib.error.URLError("down")
        ):
            with self.assertLogs("announcements.discord", "WARNING") as logs:
                self.add_page()
        self.assertTrue(Page.objects.filter(slug="harbor").exists())
        self.assertNotIn("abc-DEF_token", "\n".join(logs.output))

    def test_an_error_status_is_logged_without_the_address(self):
        self.hook()
        error = urllib.error.HTTPError(URL, 429, "Too Many Requests", {}, None)
        with mock.patch.object(discord, "_post", side_effect=error):
            with self.assertLogs("announcements.discord", "WARNING") as logs:
                self.add_page()
        self.assertIn("429", "\n".join(logs.output))
        self.assertNotIn("abc-DEF_token", "\n".join(logs.output))

    def test_nothing_is_sent_before_the_commit(self):
        self.hook()
        self.client.post(reverse("admin:pages_page_add"), self.page_data())
        # The test is wrapped in a transaction that is never committed: the callbacks wait.
        self.assertEqual(self.sent, [])

    def test_the_request_does_not_wait_for_discord(self):
        with mock.patch.object(discord.threading, "Thread") as thread:
            REAL_DISPATCH(lambda: None)
        thread.assert_called_once()
        self.assertTrue(thread.call_args.kwargs["daemon"])

    def test_a_save_asks_nothing_more_than_the_settings_while_the_module_is_off(self):
        make_settings(announcements_enabled=False)
        page = Page.objects.create(title="P", slug="p", content_md="x")
        with CaptureQueriesContext(connection) as reading:
            get_instance_settings()
        with CaptureQueriesContext(connection) as announcing:
            self.assertFalse(discord.announce(page, created=True))
        self.assertEqual(len(announcing), len(reading))
        with CaptureQueriesContext(connection) as asking:
            self.assertFalse(discord.can_announce(None, Page))
        self.assertEqual(len(asking), len(reading))


class ModuleTests(Base):
    def test_it_is_off_by_default_and_its_admin_goes_away_when_off(self):
        make_settings(announcements_enabled=False)
        response = self.client.get(
            reverse("admin:announcements_discordwebhook_changelist")
        )
        self.assertIn(response.status_code, (403, 404))
        make_settings(announcements_enabled=True)
        response = self.client.get(
            reverse("admin:announcements_discordwebhook_changelist")
        )
        self.assertEqual(response.status_code, 200)

    def test_the_menu_and_the_permissions_follow_the_module(self):
        url = reverse("admin:announcements_discordwebhook_changelist")

        def links():
            groups = self.client.get(reverse("admin:index")).context[
                "sidebar_navigation"
            ]
            return [
                str(item["link"])
                for group in groups
                for item in group["items"]
                if item["has_permission"]
            ]

        self.assertIn(url, links())
        make_settings(announcements_enabled=False)
        self.assertNotIn(url, links())
        # The webhooks are kept, only hidden.
        self.hook()
        make_settings(announcements_enabled=True)
        self.assertEqual(DiscordWebhook.objects.count(), 1)

    def test_the_first_start_form_offers_it_unticked(self):
        from setup.forms import ConfigureForm

        field = ConfigureForm().fields["announcements_enabled"]
        self.assertFalse(field.initial)

    def test_the_default_of_a_fresh_instance(self):
        from setup.models import InstanceSettings

        self.assertFalse(
            InstanceSettings._meta.get_field("announcements_enabled").default
        )

    @override_settings(INSTANCE_OVERRIDES={"announcements_enabled": False})
    def test_the_environment_can_lock_it(self):
        from setup.services import get_instance_settings

        make_settings(announcements_enabled=True)
        config = get_instance_settings()
        self.assertFalse(config.announcements_enabled)
        self.assertEqual(config.locked["announcements_enabled"], "ENABLE_ANNOUNCEMENTS")
