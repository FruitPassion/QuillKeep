import importlib.util
import tomllib
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase

SCRIPT = Path(settings.BASE_DIR).parents[1] / "scripts" / "changelog-section.py"

CHANGELOG = """# Changelog

## [Unreleased]

### Added

- Coming soon.

## [1.2.0] - 2027-01-01

### Fixed

- A bug.

## [1.10.0] - 2026-12-01

- Ten.

## [0.1.0] - 2026-06-01

- First.
"""


@skipUnless(SCRIPT.is_file(), "the scripts of the repository are not in this image")
class ChangelogSectionTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        spec = importlib.util.spec_from_file_location("changelog_section", SCRIPT)
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)

    def test_the_section_of_a_version(self):
        self.assertEqual(
            self.tool.release_notes(CHANGELOG, "1.2.0"), "### Fixed\n\n- A bug."
        )
        self.assertEqual(self.tool.release_notes(CHANGELOG, "0.1.0"), "- First.")

    def test_a_version_is_not_matched_by_its_prefix_nor_by_a_pattern(self):
        self.assertEqual(self.tool.release_notes(CHANGELOG, "1.1"), "")
        self.assertEqual(self.tool.release_notes(CHANGELOG, "1.2"), "")
        self.assertEqual(self.tool.release_notes(CHANGELOG, "1x2x0"), "")
        self.assertEqual(self.tool.release_notes(CHANGELOG, "1.10.0"), "- Ten.")

    def test_an_unknown_stable_version_has_no_notes(self):
        self.assertEqual(self.tool.release_notes(CHANGELOG, "9.9.9"), "")

    def test_a_pre_release_without_a_section_gets_the_unreleased_notes(self):
        self.assertEqual(
            self.tool.release_notes(CHANGELOG, "2.0.0-rc1"),
            "### Added\n\n- Coming soon.",
        )

    def test_the_changelog_of_the_repository_feeds_a_release(self):
        # The version of pyproject.toml has its notes: a release bumps both files together.
        text = self.tool.CHANGELOG.read_text(encoding="utf-8")
        pyproject = tomllib.loads(
            (self.tool.CHANGELOG.parent / "pyproject.toml").read_text(encoding="utf-8")
        )
        version = (pyproject.get("project") or pyproject["tool"]["poetry"])["version"]
        self.assertIn("## [Unreleased]", text)
        self.assertTrue(
            self.tool.release_notes(text, version), f"no notes for {version}"
        )
