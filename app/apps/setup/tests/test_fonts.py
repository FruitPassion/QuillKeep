import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from setup import fonts
from setup.models import CustomFont
from setup.preview import preview_css  # noqa: F401  (the URL below)
from setup.services import get_instance_settings
from setup.tests.utils import InstanceTestCase, make_settings

UPLOAD = "admin:setup_instancesettings_font_upload"
DELETE = "admin:setup_instancesettings_font_delete"
CSS = "admin:setup_instancesettings_preview_css"


def font_file(name="Dragon_Script.woff2", head=b"wOF2", size=64):
    return SimpleUploadedFile(name, head + b"\0" * (size - len(head)))


class ValidationTests(SimpleTestCase):
    def test_each_format_is_accepted_by_its_signature(self):
        for name, head in (
            ("a.woff2", b"wOF2"),
            ("a.woff", b"wOFF"),
            ("a.ttf", b"\x00\x01\x00\x00"),
            ("a.otf", b"OTTO"),
        ):
            self.assertEqual(
                fonts.validate_font_upload(font_file(name, head)),
                "." + name.split(".")[1],
            )

    def test_the_name_and_the_content_must_agree(self):
        for upload in (
            font_file("a.png"),
            font_file("a.woff2", head=b"OTTO"),
            font_file("a.ttf", head=b"<svg"),
        ):
            with self.assertRaises(ValidationError):
                fonts.validate_font_upload(upload)

    def test_a_heavy_font_is_refused(self):
        with self.assertRaises(ValidationError):
            fonts.validate_font_upload(font_file(size=fonts.MAX_FONT_BYTES + 1))

    def test_the_name_comes_from_the_file(self):
        self.assertEqual(
            fonts.font_name_from_filename("Dragon_Script.woff2"), "Dragon Script"
        )
        self.assertEqual(fonts.font_name_from_filename("a;}</style>.ttf"), "style")
        self.assertEqual(fonts.font_name_from_filename("???.woff2"), "Font")
        self.assertEqual(len(fonts.font_name_from_filename("x" * 100 + ".ttf")), 40)


class FontTestCase(InstanceTestCase):
    def setUp(self):
        self._media = tempfile.TemporaryDirectory()
        self.addCleanup(self._media.cleanup)
        override = override_settings(MEDIA_ROOT=self._media.name)
        override.enable()
        self.addCleanup(override.disable)
        make_settings()
        self.admin = get_user_model().objects.create_superuser(
            "root", "r@example.com", "pw"
        )
        self.client.force_login(self.admin)

    def upload(self, **kwargs):
        return self.client.post(reverse(UPLOAD), {"file": font_file(**kwargs)})


class UploadTests(FontTestCase):
    def test_an_upload_creates_the_font_and_answers_with_its_cards(self):
        data = self.upload().json()
        row = CustomFont.objects.get()
        self.assertEqual(row.name, "Dragon Script")
        self.assertEqual(data["key"], f"custom-{row.pk}")
        self.assertIn("@font-face", data["css"])
        self.assertIn(f"wf-custom-{row.pk}", data["css"])
        self.assertIn("/media/fonts/", data["css"])
        for field in ("heading_font", "body_font"):
            self.assertIn(f'name="{field}"', data["cards"][field])
            self.assertIn(f'value="{data["key"]}"', data["cards"][field])
            self.assertIn("data-font-delete", data["cards"][field])

    def test_a_refusal_says_why_and_stores_nothing(self):
        response = self.upload(name="a.exe")
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json())
        self.assertFalse(CustomFont.objects.exists())

    def test_there_is_a_limit(self):
        for _ in range(fonts.MAX_CUSTOM_FONTS):
            self.assertEqual(self.upload().status_code, 200)
        self.assertEqual(self.upload().status_code, 400)

    def test_the_settings_form_offers_the_font_in_both_pickers(self):
        key = self.upload().json()["key"]
        html = self.client.get(
            reverse("admin:setup_instancesettings_change", args=[1])
        ).content.decode()
        self.assertEqual(html.count(f'data-font-key="{key}"'), 2)
        self.assertEqual(html.count("data-font-add"), 2)
        self.assertIn("@font-face", html)

    def test_only_those_who_may_change_the_settings(self):
        self.client.logout()
        self.assertEqual(
            self.client.post(reverse(UPLOAD), {"file": font_file()}).status_code, 302
        )
        staff = get_user_model().objects.create_user(
            "s", "s@example.com", "pw", is_staff=True
        )
        self.client.force_login(staff)
        self.assertEqual(self.upload().status_code, 403)
        staff.user_permissions.add(
            Permission.objects.get(codename="change_instancesettings")
        )
        self.client.force_login(get_user_model().objects.get(pk=staff.pk))
        self.assertEqual(self.upload().status_code, 200)

    def test_only_post(self):
        self.assertEqual(self.client.get(reverse(UPLOAD)).status_code, 405)


class UseTests(FontTestCase):
    def test_a_chosen_font_is_declared_and_used_by_the_site(self):
        key = self.upload().json()["key"]
        pk = key.removeprefix("custom-")
        make_settings(heading_font=key, body_font="")
        css = get_instance_settings().theme_css
        self.assertIn(f"@font-face{{font-family:'wf-custom-{pk}'", css)
        self.assertIn(f"--font-heading:'wf-custom-{pk}'", css)
        self.assertNotIn("--font-body", css)

    def test_a_font_nobody_chose_is_not_declared(self):
        self.upload()
        self.assertNotIn("@font-face", get_instance_settings().theme_css)

    def test_the_preview_applies_the_font_before_it_is_saved(self):
        key = self.upload().json()["key"]
        data = self.client.post(
            reverse(CSS), {"theme": "classic", "body_font": key}
        ).json()
        self.assertIn("@font-face", data["css"])
        self.assertIn(
            f"--font-body:'wf-custom-{key.removeprefix('custom-')}'", data["css"]
        )

    def test_a_font_that_is_gone_falls_back_to_the_theme(self):
        make_settings(body_font="custom-999")
        self.assertNotIn("custom-999", get_instance_settings().theme_css)

    def test_the_choice_is_valid_in_the_form(self):
        from setup.admin import InstanceSettingsForm

        key = self.upload().json()["key"]
        self.assertIn(
            key,
            [value for value, _ in InstanceSettingsForm().fields["body_font"].choices],
        )


class DeleteTests(FontTestCase):
    def test_deleting_removes_the_file_and_resets_the_settings(self):
        key = self.upload().json()["key"]
        row = CustomFont.objects.get()
        path = row.file.path
        make_settings(heading_font=key, body_font=key)
        response = self.client.post(reverse(DELETE, args=[row.pk]))
        self.assertEqual(response.json(), {"ok": True})
        self.assertFalse(CustomFont.objects.exists())
        from pathlib import Path

        self.assertFalse(Path(path).exists())
        settings_row = get_instance_settings()
        self.assertNotIn("custom-", settings_row.theme_css)
        from setup.models import InstanceSettings

        stored = InstanceSettings.objects.get(pk=1)
        self.assertEqual((stored.heading_font, stored.body_font), ("", ""))

    def test_deleting_a_font_that_is_gone_is_not_an_error(self):
        self.assertEqual(
            self.client.post(reverse(DELETE, args=[999])).json(), {"ok": True}
        )
