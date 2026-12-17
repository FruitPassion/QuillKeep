"""How sure the wiki is of a page: the field, its mark, and the search that leaves out the rest."""

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import translation

from core.certainty import CERTAINTY_CHOICES, CONFIRMED, RUMOUR, SPECULATIVE
from pages.models import Page
from setup.tests.utils import InstanceTestCase, make_settings

User = get_user_model()


class CertaintyTests(InstanceTestCase):
    def setUp(self):
        make_settings()
        translation.activate("en")
        self.addCleanup(translation.deactivate)
        self.sure = Page.objects.create(
            title="Lantern Guild", slug="guild", content_md="The guild keeps lanterns."
        )
        self.rumour = Page.objects.create(
            title="Lantern legend",
            slug="legend",
            content_md="They say the lanterns hold starlight.",
            certainty=RUMOUR,
        )
        self.unsure = Page.objects.create(
            title="Lantern origin",
            slug="origin",
            content_md="Perhaps the lanterns came from Corvane.",
            certainty=SPECULATIVE,
        )

    def test_a_page_is_confirmed_unless_said_otherwise(self):
        self.assertEqual(self.sure.certainty, CONFIRMED)
        self.assertEqual(
            [value for value, _label in CERTAINTY_CHOICES],
            ["", "probable", "speculative", "rumour"],
        )

    def test_the_mark_is_on_the_page_only_when_it_is_not_confirmed(self):
        self.assertNotContains(self.client.get("/guild/"), "certainty-badge")
        page = self.client.get("/legend/")
        self.assertContains(page, '<span class="certainty-badge')
        self.assertContains(page, ">Rumour</span>")
        self.assertContains(page, "What is said, without proof.")

    def test_the_mark_is_in_the_language_of_the_reader(self):
        with translation.override("fr"):
            self.assertEqual(self.rumour.get_certainty_display(), "Rumeur")

    def test_search_finds_everything_by_default(self):
        response = self.client.get(reverse("search"), {"q": "lanterns"})
        self.assertEqual(
            {r["page"].slug for r in response.context["results"]},
            {"guild", "legend", "origin"},
        )
        self.assertContains(response, ">Rumour</span>")
        self.assertContains(response, ">Speculative</span>")

    def test_search_can_leave_out_what_is_not_confirmed(self):
        response = self.client.get(
            reverse("search"), {"q": "lanterns", "confirmed": "1"}
        )
        self.assertEqual(
            [r["page"].slug for r in response.context["results"]], ["guild"]
        )
        self.assertNotContains(response, "certainty-badge")
        self.assertContains(response, 'name="confirmed"')
        self.assertContains(response, "checked")

    def test_the_filter_comes_before_the_limit(self):
        for number in range(60):
            Page.objects.create(
                title=f"Lantern rumour {number}",
                slug=f"rumour-{number}",
                content_md="lanterns lanterns lanterns lanterns",
                certainty=RUMOUR,
            )
        response = self.client.get(
            reverse("search"), {"q": "lanterns", "confirmed": "1"}
        )
        self.assertEqual(
            [r["page"].slug for r in response.context["results"]], ["guild"]
        )

    def test_the_link_preview_tells_it(self):
        preview = self.client.get(reverse("page-preview", args=[self.rumour.pk])).json()
        self.assertEqual(preview["certainty"], "Rumour")
        self.assertEqual(preview["certainty_hint"], "What is said, without proof.")
        sure = self.client.get(reverse("page-preview", args=[self.sure.pk])).json()
        self.assertEqual(sure["certainty"], "")
        self.assertEqual(sure["certainty_hint"], "")

    def test_the_admin_edits_and_filters_it(self):
        admin = User.objects.create_superuser("root", "r@example.org", "pw")
        self.client.force_login(admin)
        form = self.client.get(
            reverse("admin:pages_page_change", args=[self.rumour.pk])
        )
        self.assertContains(form, 'name="certainty"')
        changelist = self.client.get(
            reverse("admin:pages_page_changelist"), {"certainty__exact": RUMOUR}
        )
        self.assertContains(changelist, "Lantern legend")
        self.assertNotContains(changelist, "Lantern Guild")
