import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

LONG_KEY = "k" * 50


def load_settings(
    module="dev", expression="settings.ACCOUNT_EMAIL_VERIFICATION", **env
):
    """Loads the settings in a fresh interpreter (they are read once, at start-up)."""
    inherited = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("EMAIL", "SITE_", "SECRET", "DEBUG"))
    }
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "import django; django.setup(); from django.conf import settings;"
            f"print({expression})",
        ],
        cwd=Path(settings.BASE_DIR).parent,
        env={
            **inherited,
            "DJANGO_SETTINGS_MODULE": f"quillkeep.settings.{module}",
            "SECRET_KEY": LONG_KEY,
            "DATA_DIR": os.environ.get("DATA_DIR", "/tmp"),
            **env,
        },
        capture_output=True,
        text=True,
    )


class EmailVerificationSettingTests(SimpleTestCase):
    def test_default_is_none(self):
        self.assertEqual(load_settings().stdout.strip(), "none")

    def test_mandatory_needs_a_mail_server(self):
        result = load_settings(EMAIL_VERIFICATION="mandatory")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("EMAIL_URL", result.stderr)

    def test_mandatory_with_smtp(self):
        result = load_settings(
            EMAIL_VERIFICATION="mandatory",
            EMAIL_URL="smtp://user:pw@mail.example.org:587",
        )
        self.assertEqual(result.stdout.strip(), "mandatory")

    def test_unknown_value(self):
        result = load_settings(EMAIL_VERIFICATION="sometimes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("EMAIL_VERIFICATION", result.stderr)


class SecretKeyTests(SimpleTestCase):
    """A production instance refuses a key that is trivial to guess."""

    def test_a_proper_key_is_accepted(self):
        result = load_settings("prod", "bool(settings.SECRET_KEY)")
        self.assertEqual(result.stdout.strip(), "True", result.stderr)

    def test_a_short_or_placeholder_key_is_refused(self):
        for key in ("toto", "changeme", "x" * 31, "django-insecure"):
            with self.subTest(key=key):
                result = load_settings("prod", SECRET_KEY=key)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("SECRET_KEY", result.stderr)

    def test_debug_may_use_a_short_one(self):
        result = load_settings("prod", "settings.DEBUG", SECRET_KEY="toto", DEBUG="1")
        self.assertEqual(result.stdout.strip(), "True", result.stderr)

    def test_the_development_settings_never_check(self):
        result = load_settings("dev", "settings.SECRET_KEY", SECRET_KEY="toto")
        self.assertEqual(result.returncode, 0, result.stderr)
