from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from pages.models import Page, Relation


class RelationInlineTests(TestCase):
    """Relations are edited from the Page form (tab), not from a menu entry."""

    def setUp(self):
        user = get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(user)
        self.a = Page.objects.create(title="A", slug="a")
        self.b = Page.objects.create(title="B", slug="b")

    def form_data(self, **extra):
        data = {
            "title": "A",
            "slug": "a",
            "type": "person",
            "visibility": "public",
            "is_published": "on",
            "show_in_nav": "on",
            "relations_out-TOTAL_FORMS": "0",
            "relations_out-INITIAL_FORMS": "0",
            "relations_out-MIN_NUM_FORMS": "0",
            "relations_out-MAX_NUM_FORMS": "1000",
        }
        data.update(extra)
        return data

    def test_page_form_has_the_relations_tab(self):
        resp = self.client.get(reverse("admin:pages_page_change", args=[self.a.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "relations_out-TOTAL_FORMS")

    def test_relation_is_created_from_the_page_form(self):
        data = self.form_data(
            **{
                "relations_out-TOTAL_FORMS": "1",
                "relations_out-0-type": Relation.Type.ALLY,
                "relations_out-0-target": self.b.pk,
                "relations_out-0-description": "",
            }
        )
        resp = self.client.post(
            reverse("admin:pages_page_change", args=[self.a.pk]), data
        )
        self.assertEqual(resp.status_code, 302)
        relation = Relation.objects.get()
        self.assertEqual(
            (relation.source, relation.target, relation.type), (self.a, self.b, "ally")
        )

    def test_relations_are_not_in_the_menu_but_still_reachable(self):
        index = self.client.get(reverse("admin:index"))
        links = [
            str(i["link"])
            for g in index.context["sidebar_navigation"]
            for i in g["items"]
        ]
        self.assertNotIn(reverse("admin:pages_relation_changelist"), links)
        self.assertEqual(
            self.client.get(reverse("admin:pages_relation_changelist")).status_code,
            200,
        )

    def test_menu_has_a_single_pages_entry_active_on_tree_list_and_form(self):
        tree_url = reverse("admin:pages_page_tree")
        urls = [
            tree_url,
            reverse("admin:pages_page_changelist"),
            reverse("admin:pages_page_change", args=[self.a.pk]),
        ]
        for url in urls:
            resp = self.client.get(url)
            items = [i for g in resp.context["sidebar_navigation"] for i in g["items"]]
            active = [i for i in items if i.get("active")]
            self.assertEqual([str(i["link"]) for i in active], [tree_url], url)
        # the list has no entry of its own any more
        links = [str(i["link"]) for i in items]
        self.assertNotIn(reverse("admin:pages_page_changelist"), links)
