import json

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from notifications.models import ChangeLog
from pages.models import NavGroup, Page


class PageTreeTests(TestCase):
    """Page tree of the admin: view and drag and drop endpoint (PageAdmin.tree_move_view)."""

    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            "root", "r@example.com", "pw"
        )
        self.client.force_login(self.user)
        self.g1 = NavGroup.objects.create(name="G1", order=1)
        self.g2 = NavGroup.objects.create(name="G2", order=2)
        self.a = Page.objects.create(title="A", slug="a", nav_group=self.g1)
        self.a1 = Page.objects.create(title="A1", slug="a1", parent=self.a)
        self.a2 = Page.objects.create(title="A2", slug="a2", parent=self.a)
        self.b = Page.objects.create(title="B", slug="b", nav_group=self.g2)
        self.b1 = Page.objects.create(title="B1", slug="b1", parent=self.b)

    # ------------------------------------------------------------ helpers
    def move(self, node, parent=None, previous=None, client=None):
        return (client or self.client).post(
            reverse("admin:pages_page_tree_move"),
            data=json.dumps(
                {
                    "node": node.pk,
                    "parent": parent.pk if parent else None,
                    "previous": previous.pk if previous else None,
                }
            ),
            content_type="application/json",
        )

    def children(self, page):
        return [p.slug for p in Page.objects.get(pk=page.pk).get_children()]

    # ------------------------------------------------------------ moves
    def test_first_child_of_the_same_parent(self):
        resp = self.move(self.a2, parent=self.a)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["ok"])
        self.assertEqual(self.children(self.a), ["a2", "a1"])

    def test_after_a_sibling(self):
        self.move(self.a1, parent=self.a, previous=self.a2)
        self.assertEqual(self.children(self.a), ["a2", "a1"])

    def test_under_another_parent_follows_its_navigation_group(self):
        resp = self.move(self.a1, parent=self.b1)
        self.assertEqual(resp.status_code, 200)
        a1 = Page.objects.get(pk=self.a1.pk)
        self.assertEqual(a1.parent_id, self.b1.pk)
        self.assertEqual(a1.nav_group_id, self.g2.pk)
        self.assertEqual(resp.json()["paths"][str(a1.pk)], "/b/b1/a1/")

    def test_subtree_navigation_group_follows_the_new_root(self):
        child = Page.objects.create(title="A11", slug="a11", parent=self.a1)
        self.move(self.a1, parent=self.b)
        self.assertEqual(Page.objects.get(pk=child.pk).nav_group_id, self.g2.pk)
        self.assertEqual(
            self.move(self.a1, parent=self.b).json()["paths"],
            {str(self.a1.pk): "/b/a1/", str(child.pk): "/b/a1/a11/"},
        )

    def test_to_the_root_level_after_a_root(self):
        self.move(self.a1, previous=self.b)
        a1 = Page.objects.get(pk=self.a1.pk)
        self.assertIsNone(a1.parent_id)
        roots = Page.objects.filter(parent__isnull=True).order_by("tree_id")
        self.assertEqual([p.slug for p in roots], ["a", "b", "a1"])

    def test_to_the_very_top_of_the_roots(self):
        self.move(self.b1)
        roots = Page.objects.filter(parent__isnull=True).order_by("tree_id")
        self.assertEqual([p.slug for p in roots], ["b1", "a", "b"])

    def test_cannot_move_a_page_inside_itself(self):
        resp = self.move(self.a, parent=self.a1)
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()["ok"])
        self.assertIsNone(Page.objects.get(pk=self.a.pk).parent_id)
        self.assertEqual(self.children(self.a), ["a1", "a2"])

    def test_refuses_a_slug_already_used_at_the_destination(self):
        Page.objects.create(title="Other a1", slug="a1", parent=self.b)
        resp = self.move(self.a1, parent=self.b)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Page.objects.get(pk=self.a1.pk).parent_id, self.a.pk)

    def test_previous_must_be_a_sibling(self):
        resp = self.move(self.a1, parent=self.a, previous=self.b1)
        self.assertEqual(resp.status_code, 400)

    def test_invalid_payload(self):
        resp = self.client.post(
            reverse("admin:pages_page_tree_move"),
            data="nope",
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_unknown_page(self):
        resp = self.client.post(
            reverse("admin:pages_page_tree_move"),
            data=json.dumps({"node": 999999, "parent": None, "previous": None}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_get_is_not_allowed(self):
        self.assertEqual(
            self.client.get(reverse("admin:pages_page_tree_move")).status_code, 405
        )

    # ------------------------------------------------------------ logs
    def test_move_is_logged(self):
        self.move(self.a1, parent=self.b)
        entry = LogEntry.objects.filter(
            object_id=str(self.a1.pk), action_flag=CHANGE
        ).first()
        self.assertIsNotNone(entry)
        self.assertTrue(
            ChangeLog.objects.filter(
                object_type="Page", object_id=self.a1.pk, action="update"
            ).exists()
        )

    def test_move_rebuilds_nothing_when_refused(self):
        self.move(self.a, parent=self.a1)
        self.assertFalse(LogEntry.objects.filter(action_flag=CHANGE).exists())

    # ------------------------------------------------------------ permissions
    def test_anonymous_is_redirected(self):
        self.client.logout()
        self.assertEqual(self.move(self.a1, parent=self.b).status_code, 302)
        self.assertEqual(Page.objects.get(pk=self.a1.pk).parent_id, self.a.pk)

    def test_staff_without_change_permission_is_refused(self):
        staff = get_user_model().objects.create_user(
            "staff", "s@example.com", "pw", is_staff=True
        )
        staff.user_permissions.add(Permission.objects.get(codename="view_page"))
        self.client.force_login(staff)
        self.assertEqual(self.move(self.a1, parent=self.b).status_code, 403)
        self.assertEqual(Page.objects.get(pk=self.a1.pk).parent_id, self.a.pk)
        self.assertEqual(
            self.client.get(reverse("admin:pages_page_tree")).status_code, 403
        )

    # ------------------------------------------------------------ pages
    def test_tree_page_lists_the_pages_with_their_paths(self):
        resp = self.client.get(reverse("admin:pages_page_tree"))
        self.assertEqual(resp.status_code, 200)
        for text in ("A1", "B1", "/a/a1/", "/b/b1/"):
            self.assertContains(resp, text)

    def test_changelist_and_form_render(self):
        self.assertEqual(
            self.client.get(reverse("admin:pages_page_changelist")).status_code,
            200,
        )
        form = self.client.get(reverse("admin:pages_page_change", args=[self.a1.pk]))
        self.assertEqual(form.status_code, 200)
        self.assertContains(form, "data-markdown-editor")

    def test_parent_cannot_be_a_descendant_in_the_form(self):
        resp = self.client.post(
            reverse("admin:pages_page_change", args=[self.a.pk]),
            data={
                "title": "A",
                "slug": "a",
                "parent": self.a1.pk,
                "type": "person",
                "visibility": "public",
                "is_published": "on",
                "show_in_nav": "on",
            },
        )
        self.assertEqual(resp.status_code, 200)  # form redisplayed with an error
        self.assertIsNone(Page.objects.get(pk=self.a.pk).parent_id)
