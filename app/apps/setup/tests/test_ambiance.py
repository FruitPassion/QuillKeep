import tempfile
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from PIL import Image

from core.utils.convert import optimize_image
from pages.models import Page
from setup import theming
from setup.ambiance import (
    BANNER_FITS,
    BANNER_POSITIONS,
    CARDS,
    DEFAULT_BANNER_FIT,
    DEFAULT_BANNER_POSITION,
    DEFAULT_VEIL,
    SHAPES,
    TEXTURES,
    VEILS,
)
from setup.fonts import FONTS
from setup.models import InstanceSettings
from setup.services import get_instance_settings
from setup.tests.utils import InstanceTestCase, make_settings
from setup.themes import DEFAULT_THEME, THEMES, get_theme

ROOT = Path(settings.BASE_DIR).parent
BASE_CSS = (ROOT / "frontend/styles/base.css").read_text()
FONTS_CSS = (ROOT / "frontend/styles/fonts.css").read_text()


def png(width, height, color=(200, 30, 30)):
    buffer = BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="PNG")
    return SimpleUploadedFile("photo.png", buffer.getvalue(), content_type="image/png")


class RegistryTests(SimpleTestCase):
    def test_every_font_is_imported_by_the_stylesheet(self):
        for key, font in FONTS.items():
            self.assertIn(f'"{font.package}/', FONTS_CSS, key)

    def test_themes_only_use_known_fonts_textures_shapes_and_cards(self):
        for key, theme in THEMES.items():
            with self.subTest(theme=key):
                for font in (theme.heading_font, theme.body_font):
                    self.assertTrue(font == "" or font in FONTS, font)
                self.assertIn(theme.texture, TEXTURES)
                self.assertIn(theme.shape, SHAPES)
                self.assertIn(theme.cards, CARDS)

    def test_the_bars_default_to_the_colours_the_admin_shows(self):
        from setup.theming import DEFAULT_FOOTER, DEFAULT_HEADER

        self.assertIn(f"--bg-header: {DEFAULT_HEADER};", BASE_CSS)
        self.assertIn(f"--bg-footer: {DEFAULT_FOOTER};", BASE_CSS)

    def test_the_stylesheet_reacts_to_every_choice(self):
        for texture in TEXTURES:
            if texture != "none":
                self.assertIn(f'html[data-texture="{texture}"]', BASE_CSS)
        for shape in SHAPES:
            if shape != "soft":
                self.assertIn(f'html[data-shape="{shape}"]', BASE_CSS)
        for cards in CARDS:
            if cards != "outlined":
                self.assertIn(f'html[data-cards="{cards}"]', BASE_CSS)
        self.assertIn("html[data-bg-image]", BASE_CSS)
        for veil in VEILS:
            if veil != DEFAULT_VEIL:
                self.assertIn(f'html[data-bg-veil="{veil}"]', BASE_CSS)
        self.assertIn("var(--font-body", BASE_CSS)
        self.assertIn("var(--font-heading", BASE_CSS)


class FontCssTests(SimpleTestCase):
    def test_a_theme_brings_its_fonts_and_the_classic_look_none(self):
        css = theming.theme_css(
            theming.build_inputs(get_theme("parchment"), None, None, None, None)
        )
        self.assertIn("--font-heading:'Cormorant Garamond Variable'", css)
        self.assertIn("--font-body:'Lora Variable'", css)
        classic = theming.theme_css(
            theming.build_inputs(get_theme(DEFAULT_THEME), None, None, None, None)
        )
        self.assertNotIn("--font-", classic)

    def test_a_chosen_font_wins_and_an_unknown_one_is_ignored(self):
        mine = theming.build_inputs(
            get_theme("neon"), None, None, None, None, "cinzel", "lora"
        )
        self.assertIn("'Cinzel Variable'", theming.theme_css(mine))
        junk = theming.build_inputs(
            get_theme("neon"), None, None, None, None, "x;}body{", ""
        )
        self.assertNotIn("x;}", theming.theme_css(junk))
        self.assertIn("'Orbitron Variable'", theming.theme_css(junk))


class HtmlAttributeTests(InstanceTestCase):
    def test_the_classic_look_adds_nothing(self):
        make_settings()
        self.assertEqual(get_instance_settings().html_attrs, "")

    def test_a_theme_sets_them(self):
        make_settings(theme="neon")
        attrs = get_instance_settings().html_attrs
        for expected in (
            'data-texture="scanlines"',
            'data-shape="sharp"',
            'data-cards="outlined"',
            "data-secondary",
        ):
            self.assertIn(expected, attrs)

    def test_a_choice_wins_over_the_theme_even_on_the_classic_look(self):
        make_settings(corner_style="round", card_style="raised", texture="grid")
        attrs = get_instance_settings().html_attrs
        self.assertIn('data-shape="round"', attrs)
        self.assertIn('data-cards="raised"', attrs)
        self.assertIn('data-texture="grid"', attrs)

    def test_unknown_values_never_reach_the_page(self):
        make_settings(texture='x" onload="alert(1)', corner_style="<b>")
        attrs = get_instance_settings().html_attrs
        self.assertNotIn("alert", attrs)
        self.assertNotIn("<", attrs)

    @override_settings(INSTANCE_OVERRIDES={"corner_style": "sharp", "texture": "dots"})
    def test_the_environment_wins(self):
        make_settings(corner_style="round")
        attrs = get_instance_settings().html_attrs
        self.assertIn('data-shape="sharp"', attrs)
        self.assertIn('data-texture="dots"', attrs)

    def test_the_page_carries_them(self):
        make_settings(theme="chrome")
        html = self.client.get("/").content.decode()
        self.assertRegex(html, r'<html[^>]*data-texture="grid"')


class ImageTests(SimpleTestCase):
    def test_a_wide_upload_becomes_a_smaller_webp(self):
        from django.db.models.fields.files import ImageFieldFile

        class Holder:
            pass

        upload = png(3000, 1000)
        field = ImageFieldFile(
            Holder(), InstanceSettings._meta.get_field("banner_image"), "x.png"
        )
        field.file = upload
        field._committed = False
        with (
            tempfile.TemporaryDirectory() as media,
            override_settings(MEDIA_ROOT=media),
        ):
            field.storage = field.field.storage
            optimize_image(field, max_width=1000)
            self.assertTrue(field.name.endswith(".webp"))
            with Image.open(Path(media) / field.name) as stored:
                self.assertEqual((stored.format, stored.width), ("WEBP", 1000))
                self.assertEqual(stored.height, round(1000 * 1000 / 3000))

    def test_an_image_already_stored_is_left_alone(self):
        class Stored:
            name = "instance/a.webp"
            _committed = True

            def __bool__(self):
                return True

        stored = Stored()
        optimize_image(stored)
        self.assertEqual(stored.name, "instance/a.webp")


class BannerAndCoverTests(InstanceTestCase):
    def setUp(self):
        self._media = tempfile.TemporaryDirectory()
        self.addCleanup(self._media.cleanup)
        override = override_settings(MEDIA_ROOT=self._media.name)
        override.enable()
        self.addCleanup(override.disable)
        make_settings()
        self.home = Page.objects.create(title="Home", slug="home", content_md="Welcome")

    def home_html(self):
        return self.client.get("/").content.decode()

    def test_no_banner_by_default(self):
        self.assertNotIn("site-hero", self.home_html())

    def test_the_banner_shows_on_the_home_page_only(self):
        make_settings(show_banner=True, tagline="A tagline", site_name="Quill")
        html = self.home_html()
        self.assertIn("site-hero", html)
        self.assertIn("A tagline", html)
        self.assertNotIn("site-hero--image", html)  # no image: a gradient
        child = Page.objects.create(
            title="Child", slug="child", parent=self.home, content_md="x"
        )
        self.assertNotIn(
            "site-hero", self.client.get(child.get_absolute_url()).content.decode()
        )

    def test_a_banner_image_is_stored_small_and_used(self):
        row = make_settings(show_banner=True)
        row.banner_image = png(3200, 900)
        row.save()
        row.refresh_from_db()
        self.assertTrue(row.banner_image.name.endswith(".webp"))
        with Image.open(row.banner_image.path) as stored:
            self.assertLessEqual(stored.width, 2000)
        html = self.home_html()
        self.assertIn("site-hero--image", html)
        # An inline url(), not a custom property: the latter is resolved against the stylesheet.
        self.assertRegex(
            html, r"background-image: [^\"]*url\('/media/instance/[^']+'\)"
        )
        self.assertNotIn("--hero-image", html)

    def test_the_banner_image_fit_and_position_reach_the_page(self):
        make_settings(show_banner=True)
        html = self.home_html()
        self.assertIn('data-fit="cover"', html)
        self.assertIn('data-position="center"', html)
        make_settings(banner_fit="tile", banner_position="bottom")
        html = self.home_html()
        self.assertIn('data-fit="tile"', html)
        self.assertIn('data-position="bottom"', html)

    def test_an_unknown_fit_or_position_falls_back(self):
        make_settings(show_banner=True, banner_fit="x;}", banner_position="<b>")
        html = self.home_html()
        self.assertIn('data-fit="cover"', html)
        self.assertIn('data-position="center"', html)

    def test_the_stylesheet_has_a_rule_for_every_fit_and_position(self):
        for fit in BANNER_FITS:
            if fit != DEFAULT_BANNER_FIT:
                self.assertIn(f'.site-hero--image[data-fit="{fit}"]', BASE_CSS)
        for position in BANNER_POSITIONS:
            if position != DEFAULT_BANNER_POSITION:
                self.assertIn(
                    f'.site-hero--image[data-position="{position}"]', BASE_CSS
                )

    def test_a_background_image_sets_the_marker_and_an_inline_style(self):
        row = make_settings()
        row.background_image = png(800, 600)
        row.save()
        html = self.home_html()
        self.assertIn("data-bg-image", html)
        self.assertIn('data-bg-veil="medium"', html)
        self.assertIn("linear-gradient(var(--bg-veil-color)", html)
        self.assertRegex(html, r"url\('/media/instance/[^']+'\)")
        self.assertNotIn("--bg-image", html)

    def test_a_page_cover_shows_and_feeds_the_link_preview(self):
        page = Page.objects.create(title="Maren", slug="maren", content_md="Text")
        page.cover_image = png(2400, 900)
        page.save()
        page.refresh_from_db()
        self.assertTrue(page.cover_image.name.endswith(".webp"))
        html = self.client.get("/maren/", follow=True).content.decode()
        self.assertIn('class="page-cover"', html)
        preview = self.client.get(reverse("page-preview", args=[page.pk])).json()
        self.assertEqual(preview["thumb_url"], page.cover_image.url)

    def test_a_page_without_cover_has_none(self):
        Page.objects.create(title="Plain", slug="plain", content_md="Text")
        self.assertNotIn(
            "page-cover", self.client.get("/plain/", follow=True).content.decode()
        )


class AdminTests(InstanceTestCase):
    def test_the_form_offers_the_choices(self):
        make_settings()
        self.client.force_login(
            get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        )
        html = self.client.get(
            reverse("admin:setup_instancesettings_change", args=[1])
        ).content.decode()
        for name in (
            "heading_font",
            "body_font",
            "texture",
            "corner_style",
            "card_style",
            "background_image",
            "show_banner",
            "banner_image",
        ):
            self.assertIn(f'name="{name}"', html)
        self.assertEqual(html.count('class="wf-font"'), (len(FONTS) + 1) * 2)


class PageTypeColourTests(InstanceTestCase):
    def test_every_type_of_page_is_covered(self):
        from pages.models import Page
        from setup.page_types import PAGE_TYPES

        known = {value for value, _label in Page.TYPE_CHOICES} - {Page.TYPE_GENERIC}
        self.assertEqual(set(PAGE_TYPES), known)

    def test_defaults_are_readable_on_both_backgrounds(self):
        from setup.page_types import PAGE_TYPES, default_color

        for key in PAGE_TYPES:
            self.assertGreaterEqual(
                theming.contrast(default_color(key, "dark"), "#14121a"), 4.5, key
            )
            self.assertGreaterEqual(
                theming.contrast(default_color(key, "light"), "#fbfaff"), 4.5, key
            )

    def test_the_theme_layer_defines_a_colour_per_type_and_mode(self):
        from setup.page_types import PAGE_TYPES

        css = theming.theme_css(
            theming.build_inputs(get_theme("forest"), None, None, None, None)
        )
        for key in PAGE_TYPES:
            self.assertEqual(css.count(f".type-{key}{{--type-color:"), 2, key)

    def test_overrides_win_and_junk_is_dropped(self):
        inputs = theming.build_inputs(
            get_theme("forest"), None, None, None, None,
            type_colors={"person": "#ff0000", "place": "not a colour", "nonsense": "#00ff00"},
        )  # fmt: skip
        css = theming.theme_css(inputs)
        self.assertIn(".type-person{--type-color:#ff0000}", css)
        self.assertNotIn("nonsense", css)
        self.assertNotIn("not a colour", css)

    def test_the_classic_look_only_uses_them_when_asked(self):
        make_settings()
        self.assertNotIn("data-type-colors", get_instance_settings().html_attrs)
        make_settings(type_colors={"person": "#aa0000"})
        self.assertIn("data-type-colors", get_instance_settings().html_attrs)
        make_settings(type_colors={}, theme="dust")
        self.assertIn("data-type-colors", get_instance_settings().html_attrs)

    def test_pages_carry_the_type_class_and_icon(self):
        make_settings(theme="forest")
        from pages.models import NavGroup

        group = NavGroup.objects.create(name="World", color="#aa5500")
        Page.objects.create(
            title="Maren", slug="maren", type="person", content_md="x", nav_group=group
        )
        html = self.client.get("/maren/", follow=True).content.decode()
        self.assertIn("--group-color: #aa5500", html)
        self.assertIn("type-badge type-person", html)
        self.assertIn("nav-node type-person", html)
        self.assertIn("fa-user type-icon", html)

    def test_the_admin_saves_the_colours_together(self):
        make_settings()
        self.client.force_login(
            get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        )
        url = reverse("admin:setup_instancesettings_change", args=[1])
        data = {
            "default_language": "en", "background_veil": "medium", "banner_fit": "cover", "banner_position": "center", "theme": "classic", "primary_color": "", "secondary_color": "",
            "header_color": "", "footer_color": "", "registration_mode": "closed",
            "public_read": "on", "type_color_person": "#AA0000", "type_color_place": "",
        }  # fmt: skip
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(InstanceSettings.load().type_colors, {"person": "#aa0000"})
        bad = self.client.post(url, {**data, "type_color_item": "red"})
        self.assertEqual(bad.status_code, 200)
        self.assertIn("type_color_item", bad.context["adminform"].form.errors)
