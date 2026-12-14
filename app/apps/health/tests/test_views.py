from django.contrib.auth.models import Permission, User
from django.urls import reverse

from campaigns.models import Campaign, Session
from health.models import IgnoredTitle
from pages.models import Page
from setup.models import InstanceSettings
from setup.tests.utils import InstanceTestCase, make_settings


class UnlinkedMentionsViewTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.drakor = Page.objects.create(title="Drakor", slug="drakor")
        self.road = Page.objects.create(
            title="Road", slug="road", content_md="Drakor walks. Drakor sleeps."
        )
        self.admin = User.objects.create_superuser("gm", "gm@example.org", "x")
        self.client.force_login(self.admin)

    def ask(self, **data):
        values = {"kind": "page", "id": self.road.pk, "text": "Drakor\r\nDrakor"}
        return self.client.post(reverse("health-unlinked-mentions"), {**values, **data})

    def turn_off(self):
        InstanceSettings.objects.filter(pk=1).update(health_enabled=False)
        InstanceSettings.objects.get(pk=1).save()

    def test_mentions_by_page(self):
        (page,) = self.ask().json()["pages"]
        self.assertEqual(
            (page["id"], page["title"], page["path"]),
            (self.drakor.pk, "Drakor", "drakor"),
        )
        self.assertEqual([m["line"] for m in page["mentions"]], [0, 1])
        self.assertEqual(page["mentions"][1]["replacement"], "[[Drakor]]")

    def test_ignore(self):
        response = self.client.post(
            reverse("health-ignore-title"), {"page": self.drakor.pk}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(IgnoredTitle.objects.get().page, self.drakor)
        self.assertEqual(self.ask().json()["pages"], [])

    def test_citing(self):
        url = reverse("health-citing", args=[self.drakor.pk])
        (result,) = self.client.get(url).json()["results"]
        self.assertEqual(result["name"], "Road")
        self.assertEqual(
            result["url"],
            reverse("admin:pages_page_change", args=[self.road.pk])
            + "#unlinked-mentions",
        )

    def test_session(self):
        campaign = Campaign.objects.create(title="C", slug="c")
        session = Session.objects.create(campaign=campaign, title="S")
        response = self.ask(kind="session", id=session.pk)
        self.assertEqual(len(response.json()["pages"]), 1)
        InstanceSettings.objects.filter(pk=1).update(campaigns_enabled=False)
        InstanceSettings.objects.get(pk=1).save()
        self.assertEqual(self.ask(kind="session").status_code, 403)

    def test_permissions(self):
        staff = User.objects.create_user("scribe", password="x", is_staff=True)
        self.client.force_login(staff)
        ignore = reverse("health-ignore-title")
        citing = reverse("health-citing", args=[self.drakor.pk])
        self.assertEqual(self.ask().status_code, 403)
        self.assertEqual(
            self.client.post(ignore, {"page": self.drakor.pk}).status_code, 403
        )
        self.assertEqual(self.client.get(citing).status_code, 403)
        self.client.force_login(User.objects.create_user("reader", password="x"))
        self.assertEqual(self.ask().status_code, 302)

    def test_editor_and_module(self):
        change = reverse("admin:pages_page_change", args=[self.road.pk])
        self.assertContains(self.client.get(change), 'data-unlinked-mentions="page"')
        self.turn_off()
        self.assertNotContains(self.client.get(change), "data-unlinked-mentions")
        self.assertEqual(self.ask().status_code, 404)

    def test_counter_on_the_page(self):
        url = self.road.get_absolute_url()
        counter = "1 unlinked mention"
        response = self.client.get(url)
        self.assertContains(response, counter)
        self.assertContains(response, "#unlinked-mentions")

        reader = User.objects.create_user("reader", password="x")
        self.client.force_login(reader)
        self.assertNotContains(self.client.get(url), counter)
        # Staff who may not change pages have nowhere to go to.
        reader.is_staff = True
        reader.save()
        self.assertNotContains(self.client.get(url), counter)
        reader.user_permissions.add(Permission.objects.get(codename="change_page"))
        self.assertContains(self.client.get(url), counter)

        self.turn_off()
        self.assertNotContains(self.client.get(url), counter)
