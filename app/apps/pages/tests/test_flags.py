from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core.visibility import VIS_PRIVATE, VIS_PUBLIC
from pages.models import Page, PageFlag
from setup.tests.utils import InstanceTestCase, make_settings


def make(title, **fields):
    return Page.objects.create(
        title=title,
        slug=title.lower().replace(" ", "-"),
        content_md="Some text.",
        visibility=fields.pop("visibility", VIS_PUBLIC),
        **fields,
    )


class FlagTestCase(InstanceTestCase):
    def setUp(self):
        super().setUp()
        make_settings()
        self.ann = User.objects.create_user("ann", password="x")
        self.bob = User.objects.create_user("bob", password="x")
        self.page = make("Harbor")
        self.client.force_login(self.ann)

    def toggle(self, page=None, kind="favourite", **data):
        page = page or self.page
        return self.client.post(reverse("toggle-flag", args=[page.pk, kind]), data)

    def kinds(self, user=None, page=None):
        return set(
            PageFlag.objects.filter(
                user=user or self.ann, page=page or self.page
            ).values_list("kind", flat=True)
        )


class ToggleTests(FlagTestCase):
    def test_a_post_puts_the_mark_on_and_a_second_one_takes_it_off(self):
        response = self.toggle()
        self.assertRedirects(
            response,
            self.page.get_absolute_url(),
            status_code=303,
            fetch_redirect_response=False,
        )
        self.assertEqual(self.kinds(), {"favourite"})
        self.toggle()
        self.assertEqual(self.kinds(), set())

    def test_the_two_marks_are_independent(self):
        self.toggle(kind="favourite")
        self.toggle(kind="later")
        self.assertEqual(self.kinds(), {"favourite", "later"})
        self.toggle(kind="favourite")
        self.assertEqual(self.kinds(), {"later"})

    def test_the_list_can_be_the_place_to_come_back_to(self):
        response = self.toggle(next="list")
        self.assertRedirects(
            response,
            reverse("my-flags"),
            status_code=303,
            fetch_redirect_response=False,
        )

    def test_the_place_to_come_back_to_is_never_an_address_from_the_request(self):
        response = self.toggle(next="https://example.org/")
        self.assertEqual(response["Location"], self.page.get_absolute_url())

    def test_a_visitor_who_is_not_signed_in_is_sent_to_sign_in(self):
        self.client.logout()
        response = self.toggle()
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])
        self.assertFalse(PageFlag.objects.exists())

    def test_an_address_that_is_read_does_not_change_anything(self):
        response = self.client.get(reverse("toggle-flag", args=[self.page.pk, "later"]))
        self.assertEqual(response.status_code, 405)
        self.assertFalse(PageFlag.objects.exists())

    def test_an_unknown_kind_is_not_found(self):
        self.assertEqual(self.toggle(kind="loved").status_code, 404)
        self.assertFalse(PageFlag.objects.exists())

    def test_a_page_that_cannot_be_read_is_not_found(self):
        hidden = make("Vault", visibility=VIS_PRIVATE)
        draft = make("Draft", is_published=False)
        below = make("Below", parent=draft)
        for page in (hidden, draft, below):
            with self.subTest(page.title):
                self.assertEqual(self.toggle(page).status_code, 404)
        self.assertFalse(PageFlag.objects.exists())

    def test_a_page_that_does_not_exist_is_not_found(self):
        response = self.client.post(reverse("toggle-flag", args=[99999, "later"]))
        self.assertEqual(response.status_code, 404)


class ListTests(FlagTestCase):
    def test_the_list_holds_only_the_marks_of_its_owner(self):
        other = make("Market")
        self.toggle(self.page, "favourite")
        PageFlag.objects.create(user=self.bob, page=other, kind="later")
        response = self.client.get(reverse("my-flags"))
        self.assertContains(response, "Harbor")
        self.assertNotContains(response, "Market")

    def test_the_list_names_each_kind(self):
        self.toggle(self.page, "later")
        response = self.client.get(reverse("my-flags"))
        sections = {s["kind"]: s["rows"] for s in response.context["sections"]}
        self.assertEqual(sections["favourite"], [])
        self.assertEqual([r["page"] for r in sections["later"]], [self.page])

    def test_a_page_that_became_private_leaves_the_list_but_keeps_its_mark(self):
        self.toggle()
        Page.objects.filter(pk=self.page.pk).update(visibility=VIS_PRIVATE)
        from pages import access

        access.bump()
        response = self.client.get(reverse("my-flags"))
        self.assertNotContains(response, "Harbor")
        self.assertEqual(self.kinds(), {"favourite"})

    def test_a_visitor_who_is_not_signed_in_is_sent_to_sign_in(self):
        self.client.logout()
        response = self.client.get(reverse("my-flags"))
        self.assertEqual(response.status_code, 302)

    def test_the_number_of_queries_does_not_grow_with_the_marks(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.client.get(reverse("my-flags"))
            return len(queries)

        self.toggle()
        count()  # warms the caches
        one = count()
        for number in range(20):
            PageFlag.objects.create(
                user=self.ann, page=make(f"Page {number}"), kind="later"
            )
        count()  # the new pages changed who may read what: computed again once
        self.assertEqual(count(), one)


class OnThePageTests(FlagTestCase):
    def test_the_buttons_show_which_marks_are_on(self):
        self.toggle(kind="later")
        html = self.client.get(self.page.get_absolute_url()).content.decode()
        self.assertEqual(html.count('aria-pressed="true"'), 1)
        self.assertEqual(html.count('aria-pressed="false"'), 1)
        self.assertIn(reverse("toggle-flag", args=[self.page.pk, "favourite"]), html)

    def test_a_visitor_sees_no_buttons_and_gets_no_cookie(self):
        self.client.logout()
        response = self.client.get(self.page.get_absolute_url())
        self.assertNotContains(response, "page-flags")
        self.assertNotContains(response, reverse("my-flags"))
        self.assertFalse(response.cookies)  # the page stays the same for everybody

    def test_the_header_links_to_the_list_for_a_signed_in_account(self):
        response = self.client.get(self.page.get_absolute_url())
        self.assertContains(response, f'href="{reverse("my-flags")}"')


class CascadeTests(FlagTestCase):
    def test_the_marks_go_with_the_page_and_with_the_account(self):
        self.toggle()
        PageFlag.objects.create(user=self.bob, page=self.page, kind="later")
        self.page.delete()
        self.assertFalse(PageFlag.objects.exists())
        other = make("Market")
        PageFlag.objects.create(user=self.bob, page=other, kind="later")
        self.bob.delete()
        self.assertFalse(PageFlag.objects.exists())
