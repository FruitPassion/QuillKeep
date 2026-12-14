"""The navigation drawer of narrow screens: its button, and the links it takes from the header."""

from setup.tests.utils import InstanceTestCase, make_settings


class DrawerTests(InstanceTestCase):
    def home(self, **settings):
        make_settings(**settings)
        response = self.client.get("/maps/")
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_the_button_opens_the_side_column(self):
        html = self.home()
        self.assertIn('aria-controls="site-nav"', html)
        self.assertIn('id="site-nav"', html)
        self.assertIn("js/common/nav-drawer.js", html)

    def test_the_modules_and_the_theme_are_in_the_header_and_in_the_drawer(self):
        html = self.home(calendar_enabled=True, campaigns_enabled=False)
        drawer = html[html.index('class="drawer-modules"') :]
        self.assertEqual(html.count('data-nav="calendar"'), 2)
        self.assertIn('data-nav="calendar"', drawer)
        self.assertIn("data-theme-toggle", drawer)
        self.assertNotIn('data-nav="campaigns"', html)
