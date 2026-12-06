"""Fonts an instance can pick for its titles and its text.

They are served by the instance itself (npm packages ``@fontsource*``, imported in
frontend/styles/fonts.css): no request to an external font service, so nothing is sent to a third
party and the wiki also works offline. A browser downloads only the fonts a page really uses.
``family`` is the name the package declares. To add one: install its package, import it in
fonts.css, add an entry here.
"""

import re
from dataclasses import dataclass
from pathlib import PurePath

from django.core.exceptions import ValidationError
from django.db.utils import OperationalError, ProgrammingError
from django.utils.translation import gettext_lazy as _

SANS = (
    "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
)
SERIF = "Georgia, 'Times New Roman', serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"


@dataclass(frozen=True)
class Font:
    key: str
    label: str
    family: str  # as declared by the font package
    fallback: str
    kind: object  # translatable: what it looks like
    package: str  # npm package, imported in frontend/styles/fonts.css
    # Only for the fonts the administrator uploads: where the file is served, and its CSS format.
    url: str = ""
    format: str = ""

    @property
    def custom(self) -> bool:
        return bool(self.url)

    @property
    def stack(self) -> str:
        return f"'{self.family}', {self.fallback}"


FONTS = {
    font.key: font
    for font in (
        Font("inter", "Inter", "Inter Variable", SANS, _("Clean sans-serif"), "@fontsource-variable/inter"),
        Font("rajdhani", "Rajdhani", "Rajdhani", SANS, _("Technical sans-serif"), "@fontsource/rajdhani"),
        Font("lora", "Lora", "Lora Variable", SERIF, _("Book serif"), "@fontsource-variable/lora"),
        Font("source-serif", "Source Serif", "Source Serif 4 Variable", SERIF, _("Readable serif"), "@fontsource-variable/source-serif-4"),
        Font("cormorant", "Cormorant Garamond", "Cormorant Garamond Variable", SERIF, _("Elegant old-style serif"), "@fontsource-variable/cormorant-garamond"),
        Font("playfair", "Playfair Display", "Playfair Display Variable", SERIF, _("High-contrast serif"), "@fontsource-variable/playfair-display"),
        Font("cinzel", "Cinzel", "Cinzel Variable", SERIF, _("Engraved capitals"), "@fontsource-variable/cinzel"),
        Font("oswald", "Oswald", "Oswald Variable", SANS, _("Condensed sans-serif"), "@fontsource-variable/oswald"),
        Font("orbitron", "Orbitron", "Orbitron Variable", SANS, _("Futuristic"), "@fontsource-variable/orbitron"),
        Font("special-elite", "Special Elite", "Special Elite", MONO, _("Typewriter"), "@fontsource/special-elite"),
        Font("jetbrains-mono", "JetBrains Mono", "JetBrains Mono Variable", MONO, _("Monospace"), "@fontsource-variable/jetbrains-mono"),
    )
}  # fmt: skip

TITLE_FONTS = ("cormorant", "cinzel", "playfair", "oswald", "orbitron", "special-elite")


def font_choices():
    own = [(f.key, f.label) for f in custom_fonts().values()]
    return (
        [("", _("Follow the theme"))] + [(f.key, f.label) for f in FONTS.values()] + own
    )


# ------------------------------------------------------------------ the fonts of the administrator
# Uploaded from the font pickers of the Instance settings (setup.font_views), served from the
# media folder like the other images of the instance.

CUSTOM_PREFIX = "custom-"
MAX_FONT_BYTES = 2 * 1024 * 1024
MAX_CUSTOM_FONTS = 20
# extension -> (CSS format, accepted first bytes of the file)
FONT_FORMATS = {
    ".woff2": ("woff2", (b"wOF2",)),
    ".woff": ("woff", (b"wOFF",)),
    ".ttf": ("truetype", (b"\x00\x01\x00\x00", b"true")),
    ".otf": ("opentype", (b"OTTO", b"\x00\x01\x00\x00")),
}


def custom_fonts() -> dict[str, Font]:
    """``{key: Font}`` of the uploaded fonts (empty before the migration has run)."""
    from .models import CustomFont

    try:
        rows = list(CustomFont.objects.all())
    except (OperationalError, ProgrammingError):
        return {}
    fonts = {}
    for row in rows:
        extension = PurePath(row.file.name).suffix.lower()
        fonts[f"{CUSTOM_PREFIX}{row.pk}"] = Font(
            f"{CUSTOM_PREFIX}{row.pk}",
            row.name,
            f"wf-custom-{row.pk}",
            SANS,
            _("Your font"),
            "",
            row.file.url.replace("'", "%27"),
            FONT_FORMATS.get(extension, ("", ()))[0],
        )
    return fonts


def all_fonts() -> dict[str, Font]:
    """The fonts of the instance and the ones uploaded."""
    return {**FONTS, **custom_fonts()}


def font_face_css(font: Font) -> str:
    """The ``@font-face`` that makes an uploaded font usable (hexadecimal and CSS-safe only).

    The weight range lets a font drawn in a single weight show as drawn in titles too, instead of
    being thickened by the browser.
    """
    fmt = f" format('{font.format}')" if font.format else ""
    return (
        f"@font-face{{font-family:'{font.family}';src:url('{font.url}'){fmt};"
        "font-weight:100 900;font-display:swap}"
    )


def font_name_from_filename(filename: str) -> str:
    """A short readable name for an uploaded font, from its file name."""
    stem = PurePath(filename).stem.replace("_", " ")
    name = re.sub(r"[^\w\- ]", "", stem)
    return re.sub(r"\s+", " ", name).strip()[:40] or "Font"


def validate_font_upload(upload) -> str:
    """Checks an uploaded font; returns its extension (with the dot) or raises ValidationError."""
    extension = PurePath(upload.name).suffix.lower()
    if extension not in FONT_FORMATS:
        raise ValidationError(_("Send a font file: .woff2, .woff, .ttf or .otf."))
    if upload.size > MAX_FONT_BYTES:
        raise ValidationError(_("This font is too heavy (2 MB at most)."))
    head = upload.read(4)
    upload.seek(0)
    if head not in FONT_FORMATS[extension][1]:
        raise ValidationError(_("This file is not a valid font."))
    return extension
