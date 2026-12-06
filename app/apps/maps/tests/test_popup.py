from django.test import TestCase
from django.urls import reverse

from maps.models import Map, MapMarker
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
