"""Fills a development database with a big, realistic wiki, to measure performance.

Not for production: it refuses to run unless DEBUG is on, and it adds data without asking.
Everything is generated from a seed, so two runs build the same wiki.
"""

import random

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

from campaigns.models import Campaign, Session
from core.visibility import VIS_GROUPS, VIS_PRIVATE, VIS_PUBLIC, VIS_USERS
from pages import access, search
from pages.models import NavGroup, Page, Relation
from pages.utils import rebuild_page_links_for

WORDS = (
    "dragon kingdom ancient forest river mountain sword crown shadow ember ivory "
    "tower harbor oracle iron silver storm valley relic guild order temple blade "
    "citadel marsh glacier desert wanderer herald warden scholar alchemist rogue"
).split()

PASSWORD = "perf-password"


class Command(BaseCommand):
    help = (
        "Generate a big wiki (pages, users, groups, campaigns) to measure performance."
    )

    def add_arguments(self, parser):
        parser.add_argument("--pages", type=int, default=5000)
        parser.add_argument("--users", type=int, default=10000)
        parser.add_argument("--groups", type=int, default=20)
        parser.add_argument("--campaigns", type=int, default=20)
        parser.add_argument("--seed", type=int, default=1)

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_perf only runs with DEBUG on (development).")
        if Page.objects.filter(slug="home").exists():
            raise CommandError(
                "This database already has a home page: use an empty one."
            )
        self.rng = random.Random(options["seed"])
        groups = self._groups(options["groups"])
        users = self._users(options["users"], groups)
        navgroups = self._navgroups()
        pages = self._pages(options["pages"], navgroups, groups, users)
        self._relations(pages)
        self._campaigns(options["campaigns"], pages, groups)
        self.stdout.write("Indexing and linking the pages...")
        search.rebuild()
        access.bump()  # bulk_create sends no signal
        for page in pages[:: max(1, len(pages) // 500)]:
            rebuild_page_links_for(page)
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(pages)} pages, {len(users)} users, {len(groups)} groups. "
                f"Sign in as perf-admin / perf-user-1 with the password {PASSWORD!r}."
            )
        )

    def _title(self, n: int = 2) -> str:
        return " ".join(self.rng.choice(WORDS) for _ in range(n)).title()

    def _groups(self, count):
        Group.objects.bulk_create(
            [Group(name=f"perf-group-{i}") for i in range(count)], ignore_conflicts=True
        )
        return list(Group.objects.filter(name__startswith="perf-group-"))

    def _users(self, count, groups):
        user_model = get_user_model()
        # One hash for everybody: hashing 10 000 passwords would take minutes.
        hashed = make_password(PASSWORD)
        user_model.objects.create(
            username="perf-admin",
            email="perf-admin@example.org",
            password=hashed,
            is_staff=True,
            is_superuser=True,
        )
        user_model.objects.bulk_create(
            [
                user_model(
                    username=f"perf-user-{i}",
                    email=f"perf-user-{i}@example.org",
                    password=hashed,
                )
                for i in range(1, count + 1)
            ]
        )
        users = list(user_model.objects.filter(username__startswith="perf-user-"))
        through = user_model.groups.through
        through.objects.bulk_create(
            [
                through(user_id=user.pk, group_id=group.pk)
                for user in users
                for group in self.rng.sample(groups, k=self.rng.randint(1, 3))
            ]
        )
        return users

    def _navgroups(self):
        visibilities = [VIS_PUBLIC] * 4 + [VIS_USERS, VIS_PRIVATE]
        return [
            NavGroup.objects.create(name=f"Perf group {i}", order=i, visibility=v)
            for i, v in enumerate(visibilities, start=1)
        ]

    def _visibility(self) -> str:
        roll = self.rng.random()
        if roll < 0.70:
            return VIS_PUBLIC
        if roll < 0.80:
            return VIS_GROUPS
        if roll < 0.90:
            return VIS_USERS
        return VIS_PRIVATE

    def _content(self, titles) -> str:
        lines = [f"# {self._title(3)}", ""]
        for _ in range(self.rng.randint(2, 5)):
            lines.append(" ".join(self.rng.choices(WORDS, k=self.rng.randint(30, 80))))
            lines.append("")
        for _ in range(self.rng.randint(0, 4)):
            label, slug = self.rng.choice(titles)
            lines.append(f"See !page:{label}:{slug} for more.")
        lines += ["", "- " + self._title(), "- " + self._title(), ""]
        return "\n".join(lines)

    def _pages(self, total, navgroups, groups, users):
        """A tree, level by level (the parents must exist before their children)."""
        # Slugs are unique over the whole wiki on purpose: that is what `!page:` looks up.
        titles = [(self._title(), f"p{i}") for i in range(total)]
        titles[0] = ("Home", "home")
        made = []
        next_index = 0
        roots = max(1, total // 120)
        with Page._tree_manager.disable_mptt_updates():
            parents = [None] * roots
            depth = 0
            while next_index < total:
                batch = []
                for parent in parents:
                    fan_out = 1 if depth == 0 else self.rng.randint(2, 5)
                    for _ in range(fan_out):
                        if next_index >= total:
                            break
                        i = next_index
                        next_index += 1
                        batch.append(
                            Page(
                                title=titles[i][0],
                                slug=titles[i][1],
                                parent=parent,
                                content_md=(
                                    ""
                                    if self.rng.random() < 0.1
                                    else self._content(titles[: i + 1][-50:])
                                ),
                                # The children inherit the group of their root; the first
                                # root, the home page, must be readable by everybody.
                                nav_group=(
                                    parent.nav_group
                                    if parent
                                    else navgroups[0]
                                    if i == 0
                                    else self.rng.choice(navgroups)
                                ),
                                type=self.rng.choice([c[0] for c in Page.TYPE_CHOICES]),
                                visibility=VIS_PUBLIC if i == 0 else self._visibility(),
                                is_published=i == 0 or self.rng.random() > 0.03,
                                lft=0,
                                rght=0,
                                tree_id=0,
                                level=depth,
                            )
                        )
                Page.objects.bulk_create(batch)
                made.extend(batch)
                parents = batch
                depth += 1
        Page._tree_manager.rebuild()
        self._access_lists(made, groups, users)
        return list(Page.objects.all())

    def _access_lists(self, pages, groups, users):
        allowed_groups = Page.allowed_groups.through
        allowed_users = Page.allowed_users.through
        edit_users = Page.edit_users.through
        rows_g, rows_u, rows_e = [], [], []
        for page in pages:
            if page.visibility == VIS_GROUPS:
                for group in self.rng.sample(groups, k=self.rng.randint(1, 3)):
                    rows_g.append(allowed_groups(page_id=page.pk, group_id=group.pk))
            elif page.visibility == VIS_USERS:
                for user in self.rng.sample(users, k=min(5, len(users))):
                    rows_u.append(allowed_users(page_id=page.pk, user_id=user.pk))
            if self.rng.random() < 0.05:
                user = self.rng.choice(users)
                rows_e.append(edit_users(page_id=page.pk, user_id=user.pk))
        allowed_groups.objects.bulk_create(rows_g)
        allowed_users.objects.bulk_create(rows_u)
        edit_users.objects.bulk_create(rows_e)

    def _relations(self, pages):
        rows = []
        for _ in range(len(pages) * 2):
            source, target = self.rng.sample(pages, k=2)  # never the same page twice
            rows.append(
                Relation(
                    source=source,
                    target=target,
                    type=self.rng.choice(Relation.Type.values),
                )
            )
        Relation.objects.bulk_create(rows)

    def _campaigns(self, count, pages, groups):
        campaigns = Campaign.objects.bulk_create(
            [
                Campaign(
                    title=f"Perf campaign {i}",
                    slug=f"perf-campaign-{i}",
                    description=" ".join(
                        self.rng.choices(WORDS, k=self.rng.randint(15, 40))
                    ),
                    visibility=self._visibility(),
                )
                for i in range(1, count + 1)
            ]
        )
        sessions = Session.objects.bulk_create(
            [
                Session(
                    campaign=campaign,
                    number=n,
                    title=self._title(3),
                    content_md=self._content([(self._title(), "home")]),
                )
                for campaign in campaigns
                for n in range(1, 11)
            ]
        )
        through = Session.entities.through
        through.objects.bulk_create(
            [
                through(session_id=s.pk, page_id=p.pk)
                for s in sessions
                for p in self.rng.sample(pages, k=3)
            ]
        )
