import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import override_settings
from django.urls import reverse

from pages.models import Page
from setup.models import InstanceSettings
from setup.page_types import PAGE_TYPES
from setup.services import get_instance_settings
from setup.tests.utils import InstanceTestCase, make_settings

CSS_URL = "admin:setup_instancesettings_preview_css"
PAGE_URL = "admin:setup_instancesettings_preview_page"
ROOT = Path(settings.BASE_DIR).parent
ALLOWED = re.compile(r"^[#a-z0-9(),.%\- :;{}'\[\]=\"]*$", re.IGNORECASE)


class PreviewTestCase(InstanceTestCase):
    def setUp(self):
        make_settings()
        self.admin = get_user_model().objects.create_superuser(
            "root", "r@example.com", "pw"
        )
        self.client.force_login(self.admin)

    def ask(self, **fields):
        return self.client.post(reverse(CSS_URL), fields)


class PreviewCssTests(PreviewTestCase):
    LOOKS = (
        {},
        {"theme": "neon"},
        {
            "theme": "parchment",
            "primary_color": "#112233",
            "secondary_color": "#445566",
        },
        {
            "theme": "chrome",
            "header_color": "#101820",
            "texture": "dots",
            "corner_style": "round",
        },
        {
            "theme": "forest",
            "heading_font": "cinzel",
            "body_font": "lora",
            "card_style": "raised",
        },
        {"corner_style": "sharp", "texture": "grid"},
    )

    def test_the_preview_is_what_saving_gives(self):
        """Same inputs, same code: the preview and the site must agree, setting by setting."""
        for look in self.LOOKS:
            with self.subTest(look=look):
                data = self.ask(**look).json()
                make_settings(**look)
                site = get_instance_settings()
                self.assertEqual(data["css"], site.theme_css)
                self.assertEqual(data["attrs"], site.theme_inputs.attributes())
                self.assertEqual(data["issues"], site.theme_issues)
                row = InstanceSettings.objects.get()
                for name in look:
                    setattr(row, name, "" if name != "theme" else "classic")
                row.theme = "classic"
                row.save()

    def test_type_colours_and_the_background_flag(self):
        data = self.ask(
            theme="forest", type_color_person="#ff0000", has_background="1"
        ).json()
        self.assertIn(".type-person{--type-color:#ff0000}", data["css"])
        self.assertIn("data-bg-image", data["attrs"])
        none = self.ask(theme="forest", has_background="").json()
        self.assertNotIn("data-bg-image", none["attrs"])

    def test_the_colour_fields_are_told_what_an_empty_field_stands_for(self):
        """Their swatches show the colour of the theme instead of an empty checkerboard."""
        from setup.themes import THEMES
        from setup.theming import DEFAULT_FOOTER, DEFAULT_HEADER

        forest = self.ask(theme="forest").json()["colors"]
        self.assertEqual(forest["primary_color"], THEMES["forest"].accent)
        self.assertEqual(forest["header_color"], THEMES["forest"].header)
        classic = self.ask(theme="classic").json()["colors"]
        self.assertEqual(classic["header_color"], DEFAULT_HEADER)
        self.assertEqual(classic["footer_color"], DEFAULT_FOOTER)
        chosen = self.ask(theme="forest", primary_color="#ff0000").json()["colors"]
        self.assertEqual(chosen["primary_color"], "#ff0000")
        for name in (
            "primary_color",
            "secondary_color",
            "header_color",
            "footer_color",
        ):
            self.assertRegex(forest[name], r"^#[0-9a-f]{6}$")

    def test_the_accent_is_part_of_the_css_the_preview_swaps(self):
        """The accent scale used to live in a <style> of its own that the preview never touched."""
        data = self.ask(theme="classic", primary_color="#ff0000").json()
        self.assertRegex(data["css"], r"--accent-600:#[0-9a-f]{6}")
        other = self.ask(theme="classic", primary_color="#0000ff").json()
        self.assertNotEqual(data["css"], other["css"])

    def test_the_veil_follows_the_form_and_junk_falls_back_to_medium(self):
        light = self.ask(has_background="1", background_veil="light").json()
        self.assertEqual(light["attrs"]["data-bg-veil"], "light")
        junk = self.ask(has_background="1", background_veil="x;}").json()
        self.assertEqual(junk["attrs"]["data-bg-veil"], "medium")
        none = self.ask(background_veil="light").json()
        self.assertNotIn("data-bg-veil", none["attrs"])

    def test_junk_is_ignored_not_an_error(self):
        response = self.ask(
            theme="nope", primary_color="red", secondary_color="#12", heading_font="x;}",
            texture='" onload="x', corner_style="<b>", type_color_person="zzz",
        )  # fmt: skip
        self.assertEqual(response.status_code, 200)
        data = response.json()
        for line in data["css"].splitlines():
            self.assertRegex(line, ALLOWED)
        for name, value in data["attrs"].items():
            self.assertNotIn("onload", name + value)
        self.assertNotIn("x;}", data["css"])

    def test_an_empty_form_is_the_classic_look(self):
        data = self.ask().json()
        self.assertEqual(data["attrs"], {})
        self.assertNotIn("--neutral", data["css"])

    @override_settings(INSTANCE_OVERRIDES={"theme": "blood", "corner_style": "sharp"})
    def test_what_the_environment_forces_stays_forced(self):
        data = self.ask(theme="neon", corner_style="round").json()
        self.assertEqual(data["attrs"]["data-shape"], "sharp")
        self.assertIn(
            "#1a0b0b", data["css"]
        )  # the header of the blood theme, not neon's

    def test_a_colour_that_is_hard_to_see_comes_with_a_warning(self):
        data = self.ask(theme="classic", secondary_color="#0a0a0a").json()
        self.assertIsInstance(data["issues"], list)

    def test_nothing_is_saved(self):
        before = InstanceSettings.objects.values().get(pk=1)
        self.ask(theme="neon", primary_color="#00ff00", type_color_person="#ff0000")
        self.assertEqual(InstanceSettings.objects.values().get(pk=1), before)

    def test_only_post(self):
        self.assertEqual(self.client.get(reverse(CSS_URL)).status_code, 405)


class PreviewAccessTests(PreviewTestCase):
    def test_visitors_are_sent_to_sign_in(self):
        self.client.logout()
        self.assertEqual(self.ask(theme="neon").status_code, 302)
        self.assertEqual(self.client.get(reverse(PAGE_URL)).status_code, 302)

    def test_staff_without_the_permission_are_refused(self):
        staff = get_user_model().objects.create_user("staff", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.ask(theme="neon").status_code, 403)
        self.assertEqual(self.client.get(reverse(PAGE_URL)).status_code, 403)
        staff.user_permissions.add(
            Permission.objects.get(codename="change_instancesettings")
        )
        self.client.force_login(get_user_model().objects.get(pk=staff.pk))
        self.assertEqual(self.ask(theme="neon").status_code, 200)
        self.assertEqual(self.client.get(reverse(PAGE_URL)).status_code, 200)


class PreviewPageTests(PreviewTestCase):
    def test_the_sample_shows_every_component(self):
        html = self.client.get(reverse(PAGE_URL)).content.decode()
        for key in PAGE_TYPES:
            self.assertIn(f"type-{key}", html, key)
        for expected in (
            "tag-chip",
            "wikilink",
            "admonition gm",
            "child-list",
            "card",
            "btn-primary",
            "nav-node",
        ):
            self.assertIn(expected, html)
        self.assertIn('<style id="site-theme">', html)

    def test_the_banner_is_always_in_the_page_but_hidden_unless_enabled(self):
        html = self.client.get(reverse(PAGE_URL)).content.decode()
        self.assertRegex(html, r'<section class="site-hero[^"]*"[^>]*\shidden')
        make_settings(show_banner=True)
        html = self.client.get(reverse(PAGE_URL)).content.decode()
        self.assertNotRegex(html, r'<section class="site-hero[^"]*"[^>]*\shidden')

    def test_a_module_that_is_off_is_in_the_page_but_hidden(self):
        make_settings(campaigns_enabled=False, calendar_enabled=True)
        html = self.client.get(reverse(PAGE_URL)).content.decode()
        self.assertRegex(html, r'data-nav="campaigns"\s+hidden')
        self.assertNotRegex(html, r'data-nav="calendar"\s+hidden')

    def test_the_public_site_has_no_link_to_a_module_that_is_off(self):
        make_settings(campaigns_enabled=False, calendar_enabled=True)
        self.client.logout()
        html = self.client.get("/").content.decode()
        self.assertNotIn('data-nav="campaigns"', html)
        self.assertIn('data-nav="calendar"', html)

    def test_what_the_preview_edits_in_place_can_be_found_in_the_page(self):
        make_settings(show_banner=True, tagline="Hello", footer_text="Bye")
        html = self.client.get(reverse(PAGE_URL)).content.decode()
        for marker in (
            "data-site-logo",
            "data-footer-text",
            "site-hero__tagline",
            "site-hero__title",
        ):
            self.assertIn(marker, html)

    def test_the_public_site_has_no_hidden_banner(self):
        Page.objects.create(title="Home", slug="home", content_md="Hi")
        self.client.logout()
        self.assertNotIn("site-hero", self.client.get("/").content.decode())

    def test_a_real_page_is_shown_like_the_site_shows_it(self):
        page = Page.objects.create(
            title="Maren", slug="maren", content_md="Hello there"
        )
        html = self.client.get(reverse(PAGE_URL), {"target": page.pk}).content.decode()
        self.assertIn("Hello there", html)
        self.assertIn('<style id="site-theme">', html)

    def test_gm_notes_stay_out_of_a_real_page_for_people_who_may_not_see_them(self):
        page = Page.objects.create(
            title="Maren", slug="maren", content_md=":::gm\nSECRET-TEXT\n:::\n\nPublic"
        )
        staff = get_user_model().objects.create_user("staff", is_staff=True)
        staff.user_permissions.add(
            Permission.objects.get(codename="change_instancesettings")
        )
        self.client.force_login(get_user_model().objects.get(pk=staff.pk))
        html = self.client.get(reverse(PAGE_URL), {"target": page.pk}).content.decode()
        self.assertNotIn("SECRET-TEXT", html)

    def test_unknown_or_unpublished_targets_show_the_sample(self):
        hidden = Page.objects.create(
            title="Hidden", slug="hidden", content_md="HIDDEN-BODY", is_published=False
        )
        for target in ("999999", "abc", str(hidden.pk), ""):
            with self.subTest(target=target):
                response = self.client.get(reverse(PAGE_URL), {"target": target})
                self.assertEqual(response.status_code, 200)
                self.assertNotIn("HIDDEN-BODY", response.content.decode())
                self.assertIn("type-place", response.content.decode())


class PanelTests(PreviewTestCase):
    def form(self):
        return self.client.get(
            reverse("admin:setup_instancesettings_change", args=[1]),
            headers={"accept-language": "en"},
        ).content.decode()

    def test_the_form_carries_the_panel(self):
        html = self.form()
        self.assertIn("data-theme-preview", html)
        self.assertIn(reverse(PAGE_URL), html)
        self.assertIn(reverse(CSS_URL), html)
        self.assertIn("Sample page", html)
        # inside the form, so that it moves with the settings, but holding no field of its own
        panel = html.split("data-theme-preview")[1].split("</section>")[0]
        self.assertNotIn("<input", panel)
        self.assertNotRegex(panel, r"<(select|button)[^>]*\sname=")

    def test_the_panel_lists_real_pages(self):
        Page.objects.create(title="Maren Ashgrove", slug="maren", content_md="x")
        self.assertIn("Maren Ashgrove", self.form())

    def test_it_knows_about_saved_images(self):
        self.assertIn('data-has-background=""', self.form())

    def test_the_script_is_part_of_the_admin_bundle(self):
        script = (ROOT / "frontend/admin/theme-preview.js").read_text()
        for field in (
            "theme",
            "heading_font",
            "corner_style",
            "show_banner",
            "background_image",
        ):
            self.assertIn(field, script)
        entry = (ROOT / "frontend/application/admin.js").read_text()
        self.assertIn("theme-preview.js", entry)
