import random

from django.contrib.auth.models import AnonymousUser, Group, User
from django.test import TestCase, override_settings

from core.visibility import VIS_GROUPS, VIS_PRIVATE, VIS_PUBLIC, VIS_USERS
from pages import access
from pages.models import NavGroup, Page

VISIBILITIES = [VIS_PUBLIC, VIS_PUBLIC, VIS_GROUPS, VIS_USERS, VIS_PRIVATE]


class AccessMatchesTheReferenceTests(TestCase):
    """``access`` (all the pages at once) must give the answer of ``Page.has_access`` as it was
    written: page by page, from the database. Same tree, same visitors, every page."""

    @classmethod
    def setUpTestData(cls):
        rng = random.Random(7)
        cls.groups = [Group.objects.create(name=f"g{i}") for i in range(3)]
        cls.navgroups = [
            NavGroup.objects.create(name=f"n{i}", order=i, visibility=vis)
            for i, vis in enumerate(VISIBILITIES)
        ]
        cls.users = [
            User.objects.create_user(f"member{i}", password="x") for i in range(6)
        ]
        cls.staff = User.objects.create_user("staff", password="x", is_staff=True)
        cls.root_user = User.objects.create_superuser("root", password="x")
        for user in cls.users:
            user.groups.set(rng.sample(cls.groups, k=rng.randint(0, 2)))
        for navgroup in cls.navgroups:
            navgroup.allowed_groups.set(rng.sample(cls.groups, k=rng.randint(0, 2)))
            navgroup.allowed_users.set(rng.sample(cls.users, k=rng.randint(0, 3)))

        pages = []
        for i in range(60):
            parent = rng.choice(pages) if pages and rng.random() < 0.7 else None
            page = Page.objects.create(
                title=f"Page {i}",
                slug=f"page-{i}",
                parent=parent,
                visibility=rng.choice(VISIBILITIES),
                nav_group=rng.choice([None, *cls.navgroups]),
            )
            page.allowed_groups.set(rng.sample(cls.groups, k=rng.randint(0, 2)))
            page.allowed_users.set(rng.sample(cls.users, k=rng.randint(0, 3)))
            if rng.random() < 0.25:
                page.edit_users.set(rng.sample(cls.users, k=1))
            if rng.random() < 0.15:
                page.edit_groups.set(rng.sample(cls.groups, k=1))
            pages.append(page)

    def visitors(self):
        return [AnonymousUser(), *self.users, self.staff, self.root_user]

    def test_every_page_for_every_visitor(self):
        pages = list(Page.objects.all())
        checked = shown = 0
        for user in self.visitors():
            ids = access.visible_page_ids(user)
            for page in pages:
                checked += 1
                expected = page._has_access_reference(user)
                shown += expected
                self.assertEqual(page.pk in ids, expected, f"{page.title} for {user!r}")
        # The tree must exercise both answers, or the comparison proves nothing.
        self.assertGreater(shown, checked // 10)
        self.assertLess(shown, checked * 9 // 10)

    def test_every_navigation_group_for_every_visitor(self):
        for user in self.visitors():
            ids = access.visible_navgroup_ids(user)
            for navgroup in NavGroup.objects.all():
                self.assertEqual(
                    navgroup.pk in ids,
                    navgroup._has_access_reference(user),
                    f"{navgroup.name} for {user!r}",
                )

    def test_has_access_agrees(self):
        user = self.users[0]
        for page in Page.objects.all()[:20]:
            self.assertEqual(page.has_access(user), page._has_access_reference(user))

    @override_settings(
        CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    )
    def test_a_fixed_number_of_queries(self):
        user = self.users[0]
        # Cold: the pages, the navigation groups, the groups of the user and the lists named on
        # pages and groups. Not one query per page (there are sixty).
        access.bump()
        with self.assertNumQueries(9):
            access.visible_page_ids(user)
        pages = list(Page.objects.all())
        with self.assertNumQueries(0):  # then it is in the cache, for every page asked
            for page in pages:
                page.has_access(user)


class AccessFollowsTheChangesTests(TestCase):
    """What is cached never outlives a change that matters."""

    def setUp(self):
        self.user = User.objects.create_user("reader", password="x")
        self.group = Group.objects.create(name="players")
        self.page = Page.objects.create(
            title="Secret", slug="secret", visibility=VIS_GROUPS
        )
        self.page.allowed_groups.add(self.group)

    def reads(self):
        return Page.objects.get(pk=self.page.pk).has_access(self.user)

    def test_joining_and_leaving_the_group(self):
        self.assertFalse(self.reads())
        self.user.groups.add(self.group)
        self.assertTrue(self.reads())
        self.user.groups.remove(self.group)
        self.assertFalse(self.reads())

    def test_changing_the_visibility(self):
        self.assertFalse(self.reads())
        Page.objects.filter(pk=self.page.pk).first()
        self.page.visibility = VIS_PUBLIC
        self.page.save()
        self.assertTrue(self.reads())

    def test_naming_the_user_or_granting_the_edit_right(self):
        self.assertFalse(self.reads())
        self.page.edit_users.add(self.user)
        self.assertTrue(self.reads())
        self.page.edit_users.remove(self.user)
        self.assertFalse(self.reads())
        self.page.visibility = VIS_USERS
        self.page.save()
        self.page.allowed_users.add(self.user)
        self.assertTrue(self.reads())

    def test_becoming_staff(self):
        self.assertFalse(self.reads())
        self.user.is_staff = True
        self.user.save()
        self.assertTrue(self.reads())

    def test_deleting_the_group(self):
        self.user.groups.add(self.group)
        self.assertTrue(self.reads())
        self.group.delete()
        self.assertFalse(self.reads())

    def test_a_private_parent_hides_its_children(self):
        child = Page.objects.create(title="Child", slug="child", parent=self.page)
        self.assertFalse(child.has_access(self.user))
        self.page.visibility = VIS_PUBLIC
        self.page.save()
        self.assertTrue(Page.objects.get(pk=child.pk).has_access(self.user))
