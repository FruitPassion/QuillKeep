"""The cost of a page must not grow with the size of the wiki, nor with the number of people.

Counted in SQL queries: the same page, asked for again, must cost the same with 5 pages in the wiki
as with 60 (it used to cost several queries *per page* of the wiki, for the navigation).
"""

from django.contrib.auth.models import Group, User
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from campaigns.models import Campaign, Session
from core.visibility import VIS_GROUPS, VIS_PRIVATE, VIS_PUBLIC
from pages.models import NavGroup, Page, Relation
from setup.tests.utils import make_settings

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(CACHES=LOCMEM)
class QueriesDoNotGrowWithTheWikiTests(TestCase):
    def setUp(self):
        make_settings()
        self.navgroup = NavGroup.objects.create(name="World", order=1)
        self.group = Group.objects.create(name="players")
        self.member = User.objects.create_user("member", password="x")
        self.member.groups.add(self.group)
        self.root = self.add(
            "Atlas", None, "The atlas links to !page:Child 0:child-0 here."
        )
        self.campaign = Campaign.objects.create(title="Road", slug="road")
        self.counter = 0

    def add(self, title, parent, content="Some text"):
        return Page.objects.create(
            title=title,
            slug=title.lower().replace(" ", "-"),
            parent=parent,
            content_md=content,
            nav_group=self.navgroup,
        )

    def grow(self, count):
        for _ in range(count):
            n = self.counter
            self.counter += 1
            child = self.add(f"Child {n}", self.root, "Back to the [[Atlas]].")
            Session.objects.create(
                campaign=self.campaign, title=f"S{n}", content_md="[[Atlas]]"
            )
            vis = (VIS_PUBLIC, VIS_GROUPS, VIS_PRIVATE)[n % 3]
            Page.objects.filter(pk=child.pk).update(visibility=vis)
            if n:
                Relation.objects.create(source=self.root, target=child)
        # saving with update() above does not tell the caches: do it as a save would
        from pages import access

        access.bump()

    def queries(self, url, user=None):
        self.client.logout()
        if user:
            self.client.force_login(user)
        self.client.get(url)  # warms what is kept
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        return len(queries)

    def test_a_page_costs_the_same_in_a_small_and_in_a_big_wiki(self):
        url = self.root.get_absolute_url()
        self.grow(5)
        small = {
            "anonymous": self.queries(url),
            "member": self.queries(url, self.member),
        }
        self.grow(55)
        big = {
            "anonymous": self.queries(url),
            "member": self.queries(url, self.member),
        }
        self.assertEqual(small["anonymous"], big["anonymous"])
        # The member's page lists the relations she may see: the same queries, more rows.
        self.assertEqual(small["member"], big["member"])
        self.assertLess(big["anonymous"], 15)

    def test_what_links_to_a_page_is_kept(self):
        """The pages and sessions that link to a page, and whether a reader who is not staff may
        fix its unlinked mentions, cost no query once kept."""
        url = self.add("Lonely", None, "Nobody links here.").get_absolute_url()
        self.grow(3)
        self.client.force_login(self.member)
        self.client.get(url)
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.client.get(url).status_code, 200)
        sql = " ".join(query["sql"] for query in queries)
        for table in ("pages_pagelink", "campaigns_sessionlink", "auth_permission"):
            self.assertNotIn(table, sql)

    def test_the_settings_are_read_once_per_request(self):
        from django.core.cache import cache

        url = self.root.get_absolute_url()
        self.client.get(url)
        asked = []
        real = cache.get

        def counting(key, *args, **kwargs):
            asked.append(key)
            return real(key, *args, **kwargs)

        cache.get = counting
        try:
            self.client.get(url)
        finally:
            del cache.get
        self.assertEqual(asked.count("instance:version"), 1)

    def test_the_sidebar_sends_the_open_branch_only(self):
        self.grow(7)
        read = self.add("Deep leaf", Page.objects.get(slug="child-0"))
        self.add(
            "Folded away", Page.objects.get(slug="child-3")
        )  # another, public branch
        html = self.client.get(read.get_absolute_url()).content.decode()
        self.assertIn(">Deep leaf<", html)  # the branch that leads to the page is open
        self.assertIn(">Child 3<", html)  # its sibling branch is there, closed...
        self.assertNotIn("Folded away", html)  # ...and what is inside it is not sent
        # Open it by reading it, and it is there.
        folded = Page.objects.get(slug="folded-away")
        self.assertIn(
            ">Folded away<", self.client.get(folded.get_absolute_url()).content.decode()
        )

    def test_the_navigation_hides_what_the_visitor_may_not_read(self):
        self.grow(6)
        html = self.client.get(self.root.get_absolute_url()).content.decode()
        public = Page.objects.get(slug="child-0")  # n % 3 == 0 -> public
        private = Page.objects.get(slug="child-2")  # n % 3 == 2 -> private
        self.assertIn(f'href="{public.get_absolute_url()}"', html)
        self.assertNotIn(f'href="{private.get_absolute_url()}"', html)
