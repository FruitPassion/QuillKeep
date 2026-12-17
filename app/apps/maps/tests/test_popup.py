from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from maps.models import Map, MapMarker, MapMarkerIcon
from pages.models import Page
from setup.tests.utils import make_settings


class PopupTests(TestCase):
    def setUp(self):
        make_settings()
        self.map = Map.objects.create(
            title="Map", slug="map", image="x.png", width_px=10, height_px=10
        )

    def marker(self, **fields):
        return MapMarker.objects.create(
            map=self.map, x=1, y=1, **{"title": "Port", **fields}
        )

    def test_the_title_is_escaped(self):
        popup = self.marker(title="<script>alert(1)</script>").popup_html
        self.assertNotIn("<script>", popup)
        self.assertIn("&lt;script&gt;", popup)

    def test_the_description_is_plain_text_with_its_line_breaks(self):
        popup = self.marker(
            description="**bold** <script>alert(1)</script>\nSecond line"
        ).popup_html
        self.assertIn("**bold**", popup)  # no Markdown
        self.assertNotIn("<strong>", popup)
        self.assertNotIn("<script>", popup)
        self.assertIn("&lt;script&gt;", popup)
        self.assertIn("<br>Second line", popup)

    def test_an_http_address_becomes_a_link(self):
        popup = self.marker(url="https://example.org/a?b=1&c=2").popup_html
        self.assertIn('href="https://example.org/a?b=1&amp;c=2"', popup)
        self.assertIn('rel="noopener"', popup)

    def test_any_other_scheme_is_dropped(self):
        for url in ("javascript:alert(1)", "data:text/html,x", "ftp://example.org/x"):
            with self.subTest(url):
                self.assertNotIn("<a ", self.marker(url=url).popup_html)

    def test_an_address_cannot_break_out_of_the_attribute(self):
        popup = self.marker(url='https://example.org/"onmouseover="alert(1)').popup_html
        self.assertNotIn('"onmouseover=', popup)

    def test_a_linked_page_wins_over_the_address(self):
        page = Page.objects.create(title="Cité", slug="cite", content_md="x")
        popup = self.marker(page=page, url="https://example.org").popup_html
        self.assertIn(page.get_absolute_url(), popup)
        self.assertNotIn("example.org", popup)

    def test_the_endpoint_serves_the_escaped_popup(self):
        self.marker(title="<img src=x onerror=alert(1)>")
        response = self.client.get(reverse("map-markers", args=["map"]))
        self.assertEqual(response.status_code, 200)
        popup = response.json()["features"][0]["properties"]["popupHtml"]
        self.assertNotIn("<img", popup)


class PinTests(PopupTests):
    def properties(self):
        response = self.client.get(reverse("map-markers", args=["map"]))
        return {
            feature["properties"]["title"]: feature["properties"]
            for feature in response.json()["features"]
        }

    def test_the_pin_of_a_marker_takes_the_icon_of_its_page_or_of_its_type(self):
        own = Page.objects.create(
            title="Own", slug="own", content_md="x", icon="fa-solid fa-dragon"
        )
        typed = Page.objects.create(
            title="Typed", slug="typed", content_md="x", type=Page.TYPE_PERSON
        )
        place = Page.objects.create(
            title="Place", slug="place", content_md="x", type=Page.TYPE_PLACE
        )
        self.marker(title="own", page=own)
        self.marker(title="typed", page=typed)
        self.marker(title="place", page=place)
        self.marker(title="free")
        found = self.properties()
        self.assertEqual(found["own"]["pageIcon"], "fa-solid fa-dragon")
        self.assertEqual(found["typed"]["pageIcon"], "fa-solid fa-user")
        self.assertEqual(found["typed"]["pageType"], "person")
        self.assertEqual(found["place"]["pageIcon"], "")  # not a pin inside a pin
        self.assertEqual(found["place"]["pageType"], "place")
        self.assertEqual(found["free"]["pageIcon"], "")
        self.assertEqual(found["free"]["pageType"], "")

    def test_the_link_of_the_popup_carries_its_style_classes(self):
        popup = self.marker(url="https://example.org").popup_html
        self.assertIn('class="map-popup__link"', popup)
        self.assertIn('class="map-popup__title"', popup)


class QueriesTests(TestCase):
    def test_the_markers_cost_the_same_queries_whatever_their_number(self):
        make_settings()
        carte = Map.objects.create(
            title="Map", slug="map", image="x.png", width_px=10, height_px=10
        )
        url = reverse("map-markers", args=["map"])

        def count():
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(self.client.get(url).status_code, 200)
            return len(queries)

        def add(n):
            for i in range(n):
                icon = MapMarkerIcon.objects.create(
                    name=f"i{i}-{carte.markers.count()}", icon="i.png"
                )
                page = Page.objects.create(
                    title=f"P{i}-{icon.pk}", slug=f"p{i}-{icon.pk}"
                )
                MapMarker.objects.create(
                    map=carte, x=1, y=1, title="M", icon=icon, page=page
                )

        add(1)
        few = count()
        add(10)
        self.assertEqual(count(), few)
