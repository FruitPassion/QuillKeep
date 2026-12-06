"""Print the section of CHANGELOG.md of a version: the notes of its release.

    python3 scripts/changelog-section.py 0.1.0

Prints nothing when the version has no section. A pre-release (0.1.0-rc1) that has none falls back
to the "Unreleased" section, which is what it contains.
"""

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"


def section(text: str, version: str) -> str:
    match = re.search(
        rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M
    )
    return match.group(1).strip() if match else ""


def release_notes(text: str, version: str) -> str:
    notes = section(text, version)
    if not notes and "-" in version:
        notes = section(text, "Unreleased")
    return notes


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: changelog-section.py VERSION")
    print(release_notes(CHANGELOG.read_text(encoding="utf-8"), sys.argv[1].lstrip("v")))
