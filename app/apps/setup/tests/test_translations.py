import re
import tokenize
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from setup.tests.utils import InstanceTestCase

APP_DIR = Path(settings.BASE_DIR)
ACCENTED = re.compile("[àâäçéèêëîïôöûùüÿœÀÂÇÉÈÊËÎÏÔÛÙÜŒ]")


def source_files(
    *suffixes, roots=("apps", "templates", "frontend", "static/js", "quillkeep")
):
    for root in roots:
        for path in (APP_DIR / root).rglob("*"):
            parts = path.relative_to(APP_DIR).parts
            if (
                path.suffix in suffixes
                and "migrations" not in parts
                and "tests" not in parts
                and "node_modules" not in parts
                and "vendor" not in parts
            ):
                yield path


class SourceLanguageTests(InstanceTestCase):
    """English is the source language: French lives in locale/ only (names of languages
    are the one exception, in settings)."""

    def test_python_strings(self):
        found = []
        for path in source_files(".py"):
            if path.name == "base.py" and path.parent.name == "settings":
                continue
            with open(path, "rb") as handle:
                for token in tokenize.tokenize(handle.readline):
                    if token.type in (
                        tokenize.STRING,
                        tokenize.COMMENT,
                    ) and ACCENTED.search(token.string):
                        found.append(f"{path.relative_to(APP_DIR)}:{token.start[0]}")
        self.assertEqual(found, [])

    def test_templates(self):
        found = []
        for path in source_files(".html", ".txt"):
            text = path.read_text()
            text = re.sub(r"\{#.*?#\}|<!--.*?-->", "", text, flags=re.S)
            if ACCENTED.search(text):
                found.append(str(path.relative_to(APP_DIR)))
        self.assertEqual(found, [])

    def test_scripts(self):
        found = []
        for path in source_files(".js"):
            text = re.sub(
                r"/\*.*?\*/|(?<![:\"'])//[^\n]*", "", path.read_text(), flags=re.S
            )
            if ACCENTED.search(text):
                found.append(str(path.relative_to(APP_DIR)))
        self.assertEqual(found, [])


class ScriptCatalogTests(InstanceTestCase):
    def test_the_catalogue_follows_the_language(self):
        french = self.client.get("/i18n/catalog/", headers={"accept-language": "fr"})
        self.assertContains(french, "Annuler")
        english = self.client.get("/i18n/catalog/", headers={"accept-language": "en"})
        self.assertNotContains(english, "Annuler")

    def test_the_admin_loads_it_before_its_scripts(self):
        self.client.force_login(
            get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        )
        html = self.client.get(reverse("admin:pages_page_add")).content.decode()
        self.assertIn('src="/i18n/catalog/"', html)
        self.assertLess(html.index("/i18n/catalog/"), html.index("application/admin"))
