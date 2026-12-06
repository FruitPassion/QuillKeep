import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from setup import theming
from setup.models import InstanceSettings
from setup.services import get_instance_settings, get_setup_token
from setup.tests.test_setup import STRONG_PASSWORD, TemporaryDataDir
from setup.tests.utils import InstanceTestCase, make_settings
from setup.themes import DEFAULT_THEME, THEMES, get_theme

STATIC = Path(settings.BASE_DIR).parent / "static"
THEME_KEYS = [key for key in THEMES if key != DEFAULT_THEME]


def inputs_for(key, **colors):
    return theming.build_inputs(
        get_theme(key),
        colors.get("primary"),
        colors.get("secondary"),
        colors.get("header"),
        colors.get("footer"),
    )


class ColourMathTests(SimpleTestCase):
    def test_contrast_of_black_and_white(self):
        self.assertAlmostEqual(theming.contrast("#000000", "#ffffff"), 21.0, places=1)
        self.assertAlmostEqual(theming.contrast("#777777", "#777777"), 1.0, places=2)

    def test_readable_text_follows_the_background(self):
        self.assertEqual(theming.readable_on("#0a0612"), theming.NEAR_WHITE)
        self.assertEqual(theming.readable_on("#fff7ff"), theming.NEAR_BLACK)
        for background in ("#2563eb", "#facc15", "#808080", "#d946ef", "#15803d"):
            best = theming.readable_on(background)
            self.assertGreaterEqual(theming.contrast(best, background), 4.5, background)

    def test_the_greys_run_the_right_way_in_each_mode(self):
        dark = theming.neutral_scale(78, 0.03, "dark")
        light = theming.neutral_scale(78, 0.03, "light")
        order = list(theming.NEUTRAL_STEPS)
        dark_l = [theming.luminance(dark[step]) for step in order]
        light_l = [theming.luminance(light[step]) for step in order]
        self.assertEqual(dark_l, sorted(dark_l))  # surfaces dark, text light
        self.assertEqual(light_l, sorted(light_l, reverse=True))
        self.assertTrue(all(re.fullmatch(r"#[0-9a-f]{6}", v) for v in dark.values()))

    def test_the_tint_follows_the_hue(self):
        # A warm theme has more red than blue in its mid greys, a cold one the opposite.
        warm = theming.neutral_scale(60, 0.04, "dark")["300"]
        cold = theming.neutral_scale(250, 0.04, "dark")["300"]
        self.assertGreater(int(warm[1:3], 16), int(warm[5:7], 16))
        self.assertGreater(int(cold[5:7], 16), int(cold[1:3], 16))


class EveryThemeTests(SimpleTestCase):
    """A theme that is hard to read cannot be added: these run for each entry of the registry."""

    def test_text_links_and_bars_are_readable_in_both_modes(self):
        for key in THEME_KEYS:
            inputs = inputs_for(key)
            for mode in ("dark", "light"):
                with self.subTest(theme=key, mode=mode):
                    scale = theming.neutral_scale(
                        inputs.theme.hue, inputs.theme.chroma, mode
                    )
                    page = theming.page_color(inputs, mode)
                    text = scale["900"] if mode == "dark" else scale["800"]
                    self.assertGreaterEqual(theming.contrast(text, page), 7.0)
                    muted = scale["450"] if mode == "dark" else scale["500"]
                    self.assertGreaterEqual(theming.contrast(muted, page), 3.0)
                    variables = theming.mode_variables(inputs, mode)
                    self.assertGreaterEqual(
                        theming.contrast(variables["--link-color"], page), 4.5
                    )
                    self.assertGreaterEqual(
                        theming.contrast(variables["--secondary-ui"], page), 3.0
                    )
                    for bar in ("header", "footer"):
                        background = variables[f"--bg-{bar}"]
                        self.assertGreaterEqual(
                            theming.contrast(variables[f"--{bar}-fg"], background), 4.5
                        )
                    button = variables["--primary-500"]
                    self.assertGreaterEqual(
                        theming.contrast(variables["--btn-fg"], button), 4.5
                    )
            self.assertEqual(theming.contrast_issues(inputs_for(key)), [])

    def test_the_generated_css_only_holds_colours_and_variables(self):
        allowed = re.compile(r"^[#a-z0-9(),.%\- :;{}'\[\]=\"]*$", re.IGNORECASE)
        for key in THEMES:
            css = theming.theme_css(inputs_for(key))
            for line in css.splitlines():
                self.assertRegex(line, allowed, (key, line))
            self.assertNotIn("<", css)

    def test_the_classic_look_adds_no_greys(self):
        css = theming.theme_css(inputs_for(DEFAULT_THEME))
        self.assertNotIn("--neutral", css)
        self.assertNotIn("--bg-header", css)  # the bars keep the stylesheet's
        self.assertIn("--secondary-600", css)

    def test_themes_tint_the_greys_and_set_the_bars(self):
        for key in THEME_KEYS:
            css = theming.theme_css(inputs_for(key))
            self.assertIn("--neutral-100", css, key)
            self.assertIn("--bg-header", css, key)
            self.assertIn('html[data-theme="light"]:root', css)
            self.assertIn('html:root:not([data-theme="light"])', css)

    def test_every_theme_has_an_accent_a_label_and_known_fonts(self):
        for key, theme in THEMES.items():
            self.assertEqual(theme.key, key)
            self.assertRegex(theme.accent, r"^#[0-9a-f]{6}$")
            self.assertTrue(str(theme.label))
            if theme.secondary:
                self.assertRegex(theme.secondary, r"^#[0-9a-f]{6}$")


class OwnColoursTests(SimpleTestCase):
    def test_a_chosen_header_wins_over_the_theme_and_gets_readable_text(self):
        for header in ("#ffffff", "#facc15", "#101010"):
            inputs = inputs_for("neon", header=header)
            variables = theming.mode_variables(inputs, "dark")
            self.assertEqual(variables["--bg-header"], header)
            self.assertGreaterEqual(
                theming.contrast(variables["--header-fg"], header), 4.5
            )

    def test_the_accent_and_secondary_fall_back_to_the_theme(self):
        inputs = inputs_for("forest")
        self.assertEqual(inputs.accent, get_theme("forest").accent)
        self.assertEqual(inputs.secondary, get_theme("forest").secondary)
        mine = inputs_for("forest", primary="#112233", secondary="#445566")
        self.assertEqual((mine.accent, mine.secondary), ("#112233", "#445566"))

    def test_without_a_secondary_it_is_the_accent(self):
        inputs = inputs_for(DEFAULT_THEME, primary="#16a34a")
        self.assertEqual(inputs.secondary, "#16a34a")


class ConfigTests(InstanceTestCase):
    def test_the_default_is_the_classic_look_with_the_old_accent(self):
        make_settings()
        config = get_instance_settings()
        self.assertEqual((config.theme, config.primary_color), ("classic", "#2563eb"))
        self.assertFalse(config.has_secondary)

    def test_a_theme_gives_its_colours_unless_set(self):
        make_settings(theme="neon")
        self.assertEqual(get_instance_settings().primary_color, THEMES["neon"].accent)
        make_settings(theme="neon", primary_color="#00ff88")
        self.assertEqual(get_instance_settings().primary_color, "#00ff88")

    def test_an_unknown_theme_is_the_classic_one(self):
        make_settings(theme="gone")
        self.assertEqual(get_instance_settings().theme, "classic")

    @override_settings(INSTANCE_OVERRIDES={"theme": "blood", "header_color": "#220000"})
    def test_the_environment_wins(self):
        make_settings(theme="forest", header_color="#000022")
        config = get_instance_settings()
        self.assertEqual(config.theme, "blood")
        self.assertEqual(config.theme_inputs.header, "#220000")
        self.assertEqual(config.locked["theme"], "SITE_THEME")

    def test_the_page_carries_the_theme(self):
        make_settings(theme="neon")
        html = self.client.get("/").content.decode()
        self.assertIn('<style id="site-theme">', html)
        self.assertIn(THEMES["neon"].header, html)
        self.assertIn(" data-secondary", html)
        self.assertIn(get_instance_settings().page_dark, html)
        self.assertIn("--secondary-600", html)

    def test_the_classic_page_has_no_secondary_marker(self):
        make_settings()
        html = self.client.get("/").content.decode()
        self.assertNotIn("data-secondary", html)
        self.assertNotIn(
            "--bg-header", html.split('id="site-theme"')[1].split("</style>")[0]
        )

    def test_text_on_the_bars_uses_variables_not_fixed_colours(self):
        make_settings(theme="parchment")
        html = self.client.get("/").content.decode()
        self.assertIn("text-[var(--header-fg)]", html)
        self.assertIn("text-[var(--footer-fg)]", html)
        self.assertNotIn("text-white", html.split("<header")[1].split("</header>")[0])


class LightModeTests(SimpleTestCase):
    """The light mode used to apply only when the OS was dark (an inverted @media)."""

    def test_it_is_selected_by_the_attribute_not_by_the_os(self):
        css = (STATIC / "css/common/tokens.light.css").read_text()
        self.assertNotIn("prefers-color-scheme", css)
        self.assertIn('html[data-theme="light"]:root', css)

    def test_the_page_sets_the_attribute_before_painting(self):
        template = (Path(settings.BASE_DIR).parent / "templates/base.html").read_text()
        self.assertIn("root.dataset.theme", template)
        self.assertNotIn("disabled>", template.split("tokens.light.css")[1][:80])


class AdminTests(InstanceTestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        make_settings()
        self.client.force_login(
            get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        )

    def test_the_form_offers_the_theme_and_the_colours(self):
        response = self.client.get(
            reverse("admin:setup_instancesettings_change", args=[1])
        )
        for name in (
            "theme",
            "primary_color",
            "secondary_color",
            "header_color",
            "footer_color",
        ):
            self.assertContains(response, f'name="{name}"')

    def test_choosing_a_theme_saves_it(self):
        url = reverse("admin:setup_instancesettings_change", args=[1])
        response = self.client.post(
            url,
            {
                "default_language": "en",
                "theme": "arcane",
                "background_veil": "medium",
                "banner_fit": "cover",
                "banner_position": "center",
                "primary_color": "",
                "secondary_color": "",
                "header_color": "",
                "footer_color": "",
                "registration_mode": "closed",
                "public_read": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        row = InstanceSettings.load()
        self.assertEqual((row.theme, row.primary_color), ("arcane", ""))

    def test_the_status_page_names_the_theme(self):
        make_settings(theme="forest")
        html = self.client.get(
            reverse("admin:setup_instancesettings_status"),
            headers={"accept-language": "en"},
        ).content.decode()
        self.assertIn("Forest", html)


class PickerTests(InstanceTestCase):
    def test_the_admin_shows_every_theme_as_a_card(self):
        from django.contrib.auth import get_user_model

        make_settings(theme="neon")
        self.client.force_login(
            get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        )
        html = self.client.get(
            reverse("admin:setup_instancesettings_change", args=[1])
        ).content.decode()
        self.assertEqual(html.count('class="wf-theme"'), len(THEMES))
        for key in THEMES:
            self.assertIn(f'value="{key}"', html)
        self.assertRegex(html, r'value="neon"\s+checked')
        self.assertIn(f'data-accent="{THEMES["neon"].accent}"', html)

    def test_an_untouched_accent_follows_the_theme(self):
        from setup.forms import ConfigureForm

        form = ConfigureForm(
            {
                "username": "boss",
                "email": "b@example.org",
                "password1": "correct-horse-battery-42",
                "password2": "correct-horse-battery-42",
                "site_name": "W",
                "theme": "neon",
                "background_veil": "medium",
                "banner_fit": "cover",
                "banner_position": "center",
                "primary_color": THEMES["neon"].accent,
                "registration_mode": "closed",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.accent_to_store(), "")
        custom = ConfigureForm({**form.data, "primary_color": "#0e7490"})
        self.assertTrue(custom.is_valid(), custom.errors)
        self.assertEqual(custom.accent_to_store(), "#0e7490")


class WizardThemeTests(TemporaryDataDir):
    """The first-start setup (step 2) offers the themes and keeps the chosen one."""

    def welcome(self):
        return self.client.post(
            reverse("setup:welcome"), {"token": get_setup_token(), "language": "en"}
        )

    def configure_data(self, **overrides):
        return {
            "username": "gm",
            "email": "gm@example.com",
            "password1": STRONG_PASSWORD,
            "password2": STRONG_PASSWORD,
            "site_name": "Mon monde",
            "public_read": "on",
            "registration_mode": "closed",
            **overrides,
        }

    def test_the_step_shows_the_themes(self):
        self.welcome()
        html = self.client.get(reverse("setup:configure")).content.decode()
        self.assertEqual(html.count('class="wf-theme"'), len(THEMES))
        self.assertIn("data-accent", html)

    def test_the_chosen_theme_is_kept_with_its_own_accent(self):
        self.welcome()
        response = self.client.post(
            reverse("setup:configure"),
            self.configure_data(theme="forest", primary_color=THEMES["forest"].accent),
        )
        self.assertEqual(response.status_code, 302)
        row = InstanceSettings.load()
        self.assertEqual((row.theme, row.primary_color), ("forest", ""))
        self.assertEqual(get_instance_settings().primary_color, THEMES["forest"].accent)
