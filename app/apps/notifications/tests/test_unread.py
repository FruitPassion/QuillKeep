from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from django.urls import reverse

from notifications.models import Notification
from notifications.queries import unread_count
from notifications.utils import notify_watchers
from pages.models import Page
from setup.tests.utils import make_settings

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(CACHES=LOCMEM)
class UnreadCountTests(TestCase):
    def setUp(self):
        make_settings()  # the setup is done: the settings are kept
        self.user = User.objects.create_user("reader", password="x")

    def test_counted_once_then_kept(self):
        Notification.objects.create(user=self.user, message="a")
        self.assertEqual(unread_count(self.user), 1)
        with self.assertNumQueries(0):
            self.assertEqual(unread_count(self.user), 1)

    def test_follows_what_is_added_read_and_removed(self):
        first = Notification.objects.create(user=self.user, message="a")
        self.assertEqual(unread_count(self.user), 1)
        Notification.objects.create(user=self.user, message="b")
        self.assertEqual(unread_count(self.user), 2)
        self.client.force_login(self.user)
        self.client.get(reverse("notif-read", args=[first.pk]))
        self.assertEqual(unread_count(self.user), 1)
        self.client.get(reverse("notif-mark-all-read"))
        self.assertEqual(unread_count(self.user), 0)
        Notification.objects.create(user=self.user, message="c").delete()
        self.assertEqual(unread_count(self.user), 0)


class NotifyWatchersTests(TestCase):
    def test_staff_and_the_editors_of_the_page_get_one_notification_each(self):
        staff = User.objects.create_user("staff", password="x", is_staff=True)
        editor = User.objects.create_user("editor", password="x")
        member = User.objects.create_user("member", password="x")
        group = Group.objects.create(name="editors")
        member.groups.add(group)
        stranger = User.objects.create_user("stranger", password="x")
        page = Page.objects.create(title="P", slug="p")
        page.edit_users.add(editor)
        page.edit_groups.add(group)

        with self.assertNumQueries(
            5
        ):  # staff, editors, group members, the insert, no more
            notify_watchers(page, "changed", "/p/")

        got = set(Notification.objects.values_list("user__username", flat=True))
        self.assertEqual(got, {staff.username, editor.username, member.username})
        self.assertNotIn(stranger.username, got)
