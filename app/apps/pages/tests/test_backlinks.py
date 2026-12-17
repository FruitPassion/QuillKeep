"""The "Mentioned in" section: the pages and the sessions whose text links to a page."""

from datetime import date
from io import StringIO

from django.contrib.auth.models import AnonymousUser, Group, User
from django.core.management import call_command

from campaigns.links import readable_campaigns, sessions_mentioning
from campaigns.models import Campaign, Session, SessionLink
from core.visibility import VIS_GROUPS, VIS_PRIVATE, VIS_PUBLIC, VIS_USERS
from pages.models import Page, PageLink
from pages.services import pages_mentioning
from setup.tests.utils import InstanceTestCase, make_settings


def make(title, content="", parent=None, **fields):
    return Page.objects.create(
        title=title,
        slug=title.lower().replace(" ", "-"),
        content_md=content,
        parent=parent,
        **fields,
    )


class BacklinkTestCase(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.baron = make("Baron", "A noble.")
        self.campaign = Campaign.objects.create(title="Hidden Road", slug="road")
        self.anonymous = AnonymousUser()
        self.staff = User.objects.create_user("gm", password="x", is_staff=True)

    def session(self, content, title="Meeting", campaign=None, **fields):
        return Session.objects.create(
            campaign=campaign or self.campaign,
            title=title,
            content_md=content,
            **fields,
        )

    def pages(self, user=None):
        return [p.title for p in pages_mentioning(self.baron, user or self.anonymous)]

    def sessions(self, user=None):
        found = sessions_mentioning(self.baron, user or self.anonymous)
        return [s.title for s in found]


class PagesMentioningTests(BacklinkTestCase):
    def test_each_page_that_links_is_listed_once(self):
        make("Tavern", "[[Baron]], [[baron|him]] and !page:the Baron:baron.")
        make("Abbey", "[[Baron]]")
        make("Elsewhere", "The Baron, without a link.")
        self.baron.content_md = "I am [[Baron]]."
        self.baron.save()
        self.assertEqual(self.pages(), ["Abbey", "Tavern"])

    def test_only_what_the_reader_may_see(self):
        make("Secret", "[[Baron]]", visibility=VIS_PRIVATE)
        make("Draft", "[[Baron]]", is_published=False)
        folder = make("Drafts", is_published=False)
        make("Under a draft", "[[Baron]]", parent=folder)
        self.assertEqual(self.pages(), [])
        self.assertEqual(self.pages(self.staff), ["Secret"])

    def test_what_changes_after_the_links_were_read(self):
        tavern = make("Tavern", "[[Baron]]")
        self.assertEqual(self.pages(), ["Tavern"])  # the links of the wiki are now kept
        make("Abbey", "[[Baron]]")
        self.assertEqual(self.pages(), ["Abbey", "Tavern"])
        tavern.is_published = False
        tavern.save()
        self.assertEqual(self.pages(), ["Abbey"])
        tavern.is_published = True
        tavern.content_md = "No link any more."
        tavern.save()
        self.assertEqual(self.pages(), ["Abbey"])

    def test_a_link_in_a_gm_note_is_nobody_s_backlink(self):
        make("Tavern", ":::gm\n[[Baron]]\n:::\n")
        self.session("!!! gm\n    [[Baron]]\n")
        self.assertEqual(self.pages(self.staff), [])
        self.assertEqual(self.sessions(self.staff), [])


class SessionsMentioningTests(BacklinkTestCase):
    def test_the_sessions_of_a_readable_campaign(self):
        self.session("[[Baron]] arrives.", title="Arrival")
        self.session("Nothing here.", title="Quiet")
        hidden = Campaign.objects.create(
            title="Plot", slug="plot", visibility=VIS_PRIVATE
        )
        self.session("!page:him:baron", title="Plot twist", campaign=hidden)
        self.assertEqual(self.sessions(), ["Arrival"])
        self.assertEqual(sorted(self.sessions(self.staff)), ["Arrival", "Plot twist"])

    def test_what_changes_after_the_sessions_were_read(self):
        self.assertEqual(self.sessions(), [])  # nothing links to the page: kept as such
        session = self.session("[[Baron]] arrives.", title="Arrival")
        self.assertEqual(self.sessions(), ["Arrival"])
        session.content_md = "He left."
        session.save()
        self.assertEqual(self.sessions(), [])
        self.session("[[Baron]] is back.", title="Return").delete()
        self.assertEqual(self.sessions(), [])

    def test_readable_campaigns_agree_with_has_access(self):
        member = User.objects.create_user("member", password="x")
        named = User.objects.create_user("named", password="x")
        group = Group.objects.create(name="players")
        member.groups.add(group)
        for visibility in (VIS_PUBLIC, VIS_PRIVATE, VIS_USERS, VIS_GROUPS):
            campaign = Campaign.objects.create(
                title=visibility, slug=f"c-{visibility}", visibility=visibility
            )
            campaign.allowed_users.add(named)
            campaign.allowed_groups.add(group)
        for user in (self.anonymous, member, named, self.staff):
            with self.subTest(user=str(user)):
                self.assertEqual(
                    set(readable_campaigns(user)),
                    {c for c in Campaign.objects.all() if c.has_access(user)},
                )

    def test_a_page_written_or_renamed_after_the_session(self):
        session = self.session("[[Lost Tower]]")
        tower = make("Lost Tower")
        self.assertEqual(sessions_mentioning(tower, self.anonymous), [session])
        tower.title = "Fallen Tower"
        tower.slug = "fallen-tower"
        tower.save()  # the former address still leads there
        self.assertEqual(sessions_mentioning(tower, self.anonymous), [session])
        tower.delete()
        self.assertIsNone(SessionLink.objects.get().to_page)

    def test_the_rebuild_command(self):
        make("Tavern", "[[Baron]]")
        self.session("[[Baron]]")
        PageLink.objects.all().delete()
        SessionLink.objects.all().delete()
        call_command("rebuild_page_links", stdout=StringIO())
        self.assertEqual(self.pages(), ["Tavern"])
        self.assertEqual(self.sessions(), ["Meeting"])


class SectionTests(BacklinkTestCase):
    def section(self, page=None, name="backlinks"):
        response = self.client.get((page or self.baron).get_absolute_url())
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        start = html.find(f'<section class="page-meta__block {name}"')
        return html[start : html.index("</section>", start)] if start >= 0 else ""

    def test_nothing_is_shown_without_a_mention(self):
        self.assertEqual(self.section(), "")

    def test_the_pages(self):
        tavern = make("Tavern", "[[Baron]]")
        self.assertIn(f'data-page-id="{tavern.pk}"', self.section())

    def test_past_twelve_the_others_are_folded(self):
        for number in range(12):
            make(f"Inn {number:02}", "[[Baron]]")
        self.assertNotIn("<details", self.section())
        make("Inn 12", "[[Baron]]")
        make("Inn 13", "[[Baron]]")
        section = self.section()
        shown, folded = section.split("<details")
        self.assertIn(">Inn 11</a>", shown)
        self.assertNotIn(">Inn 12</a>", shown)
        self.assertIn("Show 2 more", folded)
        self.assertIn(">Inn 13</a>", folded)

    def test_sessions_that_mention_and_related_ones_make_one_list(self):
        old = self.session("[[Baron]]", title="Old talk", date=date(2026, 1, 1))
        new = self.session("Quiet.", title="New deed", date=date(2026, 2, 1), number=3)
        new.entities.add(self.baron)
        self.session("[[Baron]]", title="Some day")
        section = self.section(name="related-sessions")
        self.assertLess(section.index("New deed"), section.index("Old talk"))
        self.assertLess(section.index("Old talk"), section.index("Some day"))
        self.assertIn(f'href="{old.get_absolute_url()}"', section)
        self.assertIn("Session 3 -", section)
        self.assertIn("Hidden Road", section)
        self.assertEqual(self.section(), "")  # not under "Mentioned in"

    def test_a_session_already_related_is_not_listed_twice(self):
        session = self.session("[[Baron]]", title="Arrival")
        session.entities.add(self.baron)
        self.assertEqual(self.section(name="related-sessions").count(">Arrival</a>"), 1)

    def test_without_the_campaigns_module_no_session(self):
        make_settings(campaigns_enabled=False)
        self.session("[[Baron]]", title="Arrival").entities.add(self.baron)
        self.assertEqual(self.section(name="related-sessions"), "")

    def test_a_folder_shows_them_too(self):
        folder = make("Nobles")
        make("Tavern", "[[Nobles]]")
        self.assertIn(">Tavern</a>", self.section(folder))
        response = self.client.get(folder.get_absolute_url())
        self.assertContains(response, "js/pages/wikilinks")
