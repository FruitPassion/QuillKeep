from django.contrib.auth import get_user_model

from campaigns.models import Campaign, Session
from maps.models import Map, MapMarker
from multilingual.services import store
from pages.models import NavGroup, Page, Tag
from setup.models import InstanceSettings
from setup.tests.utils import MultilingualTestCase, make_settings
from timeline.models import (
    Calendar,
    CalendarEntry,
    CalendarInstant,
    CalendarMonth,
    CalendarSpan,
)


class PublicWorldTestCase(MultilingualTestCase):
    """The site is written in English and translated into French, here and there."""

    def setUp(self):
        super().setUp()
        make_settings(default_language="en", site_name="The Keep", tagline="A wiki")
        self.group = NavGroup.objects.create(name="World", order=1)
        self.region = Page.objects.create(
            title="Region",
            slug="region",
            content_md="The region.",
            nav_group=self.group,
        )
        self.keep = Page.objects.create(
            title="Keep", slug="keep", parent=self.region, content_md="The keep."
        )
        self.tower = Page.objects.create(
            title="Tower", slug="tower", parent=self.region, content_md="The tower."
        )
        self.tag = Tag.objects.create(name="Fortress", slug="fortress")
        self.keep.tags.add(self.tag)
        store(self.group, "fr", {"name": "Monde"})
        store(self.region, "fr", {"title": "Région", "content_md": "La région."})
        store(self.keep, "fr", {"title": "Donjon", "content_md": "Le donjon."})
        store(self.tower, "fr", {"title": "Tour"})  # the body is not translated yet
        store(self.tag, "fr", {"name": "Forteresse"})


class PageTests(PublicWorldTestCase):
    def test_the_main_language_is_untouched(self):
        html = self.client.get("/en/region/keep/").content.decode()
        self.assertIn("The keep.", html)
        self.assertNotIn("Donjon", html)
        self.assertNotIn("Not available", html)

    def test_a_translated_page(self):
        html = self.client.get("/fr/region/keep/").content.decode()
        self.assertIn("<title>Donjon", html.replace("\n", "").replace("  ", ""))
        self.assertIn("Le donjon.", html)
        self.assertNotIn("The keep.", html)
        self.assertNotIn("translation-notice", html)

    def test_the_address_is_the_same_in_every_language(self):
        self.assertEqual(self.client.get("/fr/region/keep/").status_code, 200)
        self.assertEqual(self.client.get("/en/region/keep/").status_code, 200)

    def test_breadcrumbs_tags_and_navigation_are_translated(self):
        html = self.client.get("/fr/region/keep/").content.decode()
        self.assertIn("Région</a>", html)  # breadcrumb and navigation
        self.assertIn("#Forteresse", html)
        self.assertIn("Monde", html)  # the navigation group
        self.assertNotIn("#Fortress", html)

    def test_the_navigation_of_each_language_is_cached_apart(self):
        fr = self.client.get("/fr/region/keep/").content.decode()
        en = self.client.get("/en/region/keep/").content.decode()
        self.assertIn("Monde", fr)
        self.assertNotIn("Monde", en)
        self.assertIn("World", en)
        self.assertNotIn(">World<", fr)

    def test_a_missing_body_is_said_and_shown_in_the_main_language(self):
        html = self.client.get("/fr/region/tower/").content.decode()
        self.assertIn("translation-notice", html)
        self.assertIn("The tower.", html)
        self.assertIn('lang="en"', html)  # the text itself is in English
        self.assertIn("Tour", html)  # the title is translated

    def test_a_language_with_no_translation_at_all(self):
        html = self.client.get("/fr/region/").content.decode()
        self.assertNotIn("translation-notice", html)  # translated
        Page.objects.create(title="Plain", slug="plain", content_md="Plain text")
        html = self.client.get("/fr/plain/").content.decode()
        self.assertIn("translation-notice", html)
        self.assertIn("Plain text", html)

    def test_wiki_links_follow_the_language(self):
        Page.objects.create(
            title="Guide",
            slug="guide",
            content_md="See !page:the keep:keep for details.",
        )
        html = self.client.get("/fr/guide/").content.decode()
        self.assertIn('href="/fr/region/keep/"', html)

    def test_a_folder_lists_its_children_translated(self):
        folder = Page.objects.create(title="Empty", slug="empty", content_md="")
        sub = Page.objects.create(
            title="Sub", slug="sub", parent=folder, content_md="x"
        )
        store(sub, "fr", {"title": "Sous-page"})
        self.assertIn("Sous-page", self.client.get("/fr/empty/").content.decode())

    def test_a_translation_saved_shows_at_once(self):
        self.client.get("/fr/region/keep/")  # navigation cached
        store(self.keep, "fr", {"title": "Donjon royal", "content_md": "Le donjon."})
        self.assertIn(
            "Donjon royal", self.client.get("/fr/region/keep/").content.decode()
        )

    def test_the_admin_never_shows_translations(self):
        user = get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(user)
        self.client.cookies["django_language"] = "fr"
        html = self.client.get(
            f"/admin/pages/page/{self.keep.pk}/change/"
        ).content.decode()
        self.assertIn('value="Keep"', html)  # the main field is not replaced
        self.assertIn('name="tr_fr_title"', html)  # the translation has its own field
        self.assertNotIn('name="title" value="Donjon"', html)


class SearchTitleTests(PublicWorldTestCase):
    def test_tags_in_french(self):
        html = self.client.get("/fr/tags/").content.decode()
        self.assertIn("Forteresse", html)


class IdentityTests(PublicWorldTestCase):
    def test_the_name_and_the_tagline_of_the_site(self):
        row = InstanceSettings.load()
        store(row, "fr", {"site_name": "Le Donjon", "tagline": "Un wiki"})
        fr = self.client.get("/fr/region/").content.decode()
        en = self.client.get("/en/region/").content.decode()
        self.assertIn("Le Donjon", fr)
        self.assertNotIn("The Keep", fr)
        self.assertIn("The Keep", en)
        self.assertNotIn("Le Donjon", en)

    def test_what_the_environment_fixes_is_not_translated(self):
        from django.test import override_settings

        row = InstanceSettings.load()
        store(row, "fr", {"site_name": "Le Donjon"})
        with override_settings(INSTANCE_OVERRIDES={"site_name": "Forced"}):
            html = self.client.get("/fr/region/").content.decode()
        self.assertIn("Forced", html)
        self.assertNotIn("Le Donjon", html)

    def test_the_admin_keeps_the_stored_name(self):
        row = InstanceSettings.load()
        store(row, "fr", {"site_name": "Le Donjon"})
        user = get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(user)
        self.client.cookies["django_language"] = "fr"
        self.assertNotIn("Le Donjon", self.client.get("/admin/").content.decode())


class CampaignTests(PublicWorldTestCase):
    def test_campaign_and_session(self):
        campaign = Campaign.objects.create(
            title="Road", slug="road", description="A long road."
        )
        session = Session.objects.create(
            campaign=campaign, title="Night", content_md="At night."
        )
        store(campaign, "fr", {"title": "Route", "description": "Une longue route."})
        store(session, "fr", {"title": "Nuit"})
        html = self.client.get("/fr/campaigns/road/").content.decode()
        self.assertIn("Route", html)
        self.assertIn("Une longue route.", html)
        self.assertIn("Nuit", html)  # the title of the session, in the list
        html = self.client.get(
            f"/fr/campaigns/road/session/{session.pk}/"
        ).content.decode()
        self.assertIn("Nuit", html)
        self.assertIn("At night.", html)
        self.assertIn("translation-notice", html)


class CalendarTests(PublicWorldTestCase):
    def test_months_entries_and_the_calendar(self):
        calendar = Calendar.objects.create(name="Reckoning", slug="reckoning")
        month = CalendarMonth.objects.create(
            calendar=calendar, order=1, name="Firstmonth", length_days=30
        )
        start = CalendarInstant.objects.create(
            calendar=calendar, year=1, month=month, day=3
        )
        span = CalendarSpan.objects.create(calendar=calendar, start=start)
        entry = CalendarEntry.objects.create(
            calendar=calendar, span=span, title="The fire", description_md="It burned."
        )
        store(month, "fr", {"name": "Premier mois"})
        store(entry, "fr", {"title": "L'incendie", "description_md": "Il a brule."})
        html = self.client.get("/fr/calendar/").content.decode()
        self.assertIn("L&#x27;incendie", html)
        self.assertIn("Premier mois", html)
        overview = self.client.get("/fr/calendar/overview/").content.decode()
        self.assertIn("Premier mois", overview)
        self.assertNotIn("Firstmonth", overview)
        self.assertIn(
            "Firstmonth", self.client.get("/en/calendar/overview/").content.decode()
        )


class JsonEndpointTests(PublicWorldTestCase):
    def test_the_page_preview_follows_the_language_of_the_address(self):
        url = f"/api/page/preview/{self.keep.pk}/"
        fr = self.client.get(url, {"lang": "fr"}).json()
        en = self.client.get(url, {"lang": "en"}).json()
        none = self.client.get(url).json()
        self.assertEqual((fr["title"], fr["url"]), ("Donjon", "/fr/region/keep/"))
        self.assertIn("Le donjon.", fr["content_html"])
        self.assertEqual((en["title"], en["url"]), ("Keep", "/en/region/keep/"))
        self.assertEqual(none["title"], "Keep")

    def test_the_cookie_and_the_browser_do_not_count(self):
        # The gateway keeps the answer by address: it must not depend on anything else.
        url = f"/api/page/preview/{self.keep.pk}/"
        self.client.cookies["django_language"] = "fr"
        response = self.client.get(url, HTTP_ACCEPT_LANGUAGE="fr")
        self.assertEqual(response.json()["title"], "Keep")

    def test_an_unknown_language_is_the_main_one(self):
        url = f"/api/page/preview/{self.keep.pk}/"
        self.assertEqual(self.client.get(url, {"lang": "xx"}).json()["title"], "Keep")

    def test_the_map_and_its_markers(self):
        game_map = Map.objects.create(
            title="Veyra", slug="veyra", image="maps/v.webp", width_px=10, height_px=10
        )
        marker = MapMarker.objects.create(
            map=game_map, title="Harbour", x=1, y=1, description="A port."
        )
        store(game_map, "fr", {"title": "Vérya"})
        store(marker, "fr", {"title": "Port", "description": "Un port."})
        config = self.client.get("/maps/veyra/config.json", {"lang": "fr"}).json()
        self.assertEqual(config["title"], "Vérya")
        features = self.client.get(
            "/maps/veyra/markers.geojson", {"lang": "fr"}
        ).json()["features"]
        self.assertEqual(features[0]["properties"]["title"], "Port")
        self.assertIn("Un port.", features[0]["properties"]["popupHtml"])
        features = self.client.get("/maps/veyra/markers.geojson").json()["features"]
        self.assertEqual(features[0]["properties"]["title"], "Harbour")


class ModuleOffTests(PublicWorldTestCase):
    def test_translations_are_kept_but_not_shown(self):
        make_settings(multilingual_enabled=False)
        with self.settings(ROOT_URLCONF="quillkeep.urls"):
            html = self.client.get("/region/keep/").content.decode()
            self.assertIn("The keep.", html)
            self.assertNotIn("Donjon", html)
            preview = self.client.get(
                f"/api/page/preview/{self.keep.pk}/", {"lang": "fr"}
            )
            self.assertEqual(preview.json()["title"], "Keep")
