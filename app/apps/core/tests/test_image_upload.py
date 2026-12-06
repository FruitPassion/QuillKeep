import tempfile
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image

from core import views
from core.models import MarkdownImage
from setup.tests.utils import InstanceTestCase, make_settings


def image_bytes(image_format, size=(8, 8)):
    out = BytesIO()
    Image.new("RGB", size, "red").save(out, format=image_format)
    return out.getvalue()


class ImageUploadTests(InstanceTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        media = tempfile.TemporaryDirectory()
        cls.addClassCleanup(media.cleanup)
        override = override_settings(MEDIA_ROOT=media.name)
        override.enable()
        cls.addClassCleanup(override.disable)

    def setUp(self):
        make_settings()
        self.staff = get_user_model().objects.create_user(
            "staff", "s@example.org", "pw", is_staff=True
        )
        self.client.force_login(self.staff)

    def upload(self, name, content, content_type="image/png"):
        return self.client.post(
            reverse("easymde-image-upload"),
            {"image": SimpleUploadedFile(name, content, content_type)},
        )

    def test_a_png_or_jpeg_is_stored_as_webp(self):
        for image_format, name in (("PNG", "a.png"), ("JPEG", "a.jpg")):
            with self.subTest(image_format):
                response = self.upload(name, image_bytes(image_format))
                self.assertEqual(response.status_code, 200)
                stored = MarkdownImage.objects.latest("pk")
                self.assertTrue(stored.file.name.endswith(".webp"))
                with stored.file.open("rb") as file, Image.open(file) as image:
                    self.assertEqual(image.format, "WEBP")

    def test_a_webp_stays_a_webp_and_a_gif_a_gif(self):
        self.assertEqual(self.upload("a.webp", image_bytes("WEBP")).status_code, 200)
        self.assertTrue(MarkdownImage.objects.latest("pk").file.name.endswith(".webp"))
        self.assertEqual(self.upload("a.gif", image_bytes("GIF")).status_code, 200)
        self.assertTrue(MarkdownImage.objects.latest("pk").file.name.endswith(".gif"))

    def test_what_is_not_an_image_is_refused_whatever_it_claims(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        for name, content, content_type in (
            ("a.png", b"not an image", "image/png"),
            ("a.png", svg, "image/png"),
            ("a.svg", svg, "image/svg+xml"),
            ("a.png", b"<html><script>alert(1)</script></html>", "image/png"),
            ("a.png", b"\x89PNG\r\n\x1a\n", "image/png"),  # a header and nothing else
            ("a.png", b"", "image/png"),
            ("a.bmp", image_bytes("BMP"), "image/bmp"),
        ):
            with self.subTest(name=name, content_type=content_type, size=len(content)):
                before = MarkdownImage.objects.count()
                response = self.upload(name, content, content_type)
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json())
                self.assertEqual(MarkdownImage.objects.count(), before)

    def test_a_too_large_file_is_refused(self):
        with mock.patch.object(views, "MAX_IMAGE_BYTES", 10):
            response = self.upload("a.png", image_bytes("PNG"))
        self.assertEqual(response.status_code, 400)

    def test_only_staff_may_upload(self):
        self.client.logout()
        response = self.upload("a.png", image_bytes("PNG"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(MarkdownImage.objects.count(), 0)
