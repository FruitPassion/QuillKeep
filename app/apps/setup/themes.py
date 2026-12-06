"""The themes an instance can start from. A theme is data: to add one, add an entry here.

``hue`` and ``chroma`` (OKLCH) tint the greys of the whole site (backgrounds, borders, text),
which is what gets it out of the blue-grey default. ``accent`` is the colour of links and buttons,
``secondary`` the colour of hovers, quotes and rules, ``header`` / ``footer`` the bars at the top
and bottom of the page (both optional: derived from the tint when left out). Every theme works in
a light and a dark mode; the visitor picks, the theme only supplies the colours of each.

``classic`` is the look the site has always had: it adds nothing to the stylesheet.
Fonts and shape are recommendations used by the font and shape settings (see setup.fonts).
"""

from dataclasses import dataclass, field

from django.utils.translation import gettext_lazy as _

DEFAULT_THEME = "classic"


@dataclass(frozen=True)
class Theme:
    key: str
    label: object  # translatable
    genres: object  # translatable, e.g. "Fantasy, history"
    hue: float = 260.0  # OKLCH hue of the greys, in degrees
    chroma: float = 0.02  # how strongly they are tinted (0 = neutral grey)
    accent: str = "#2563eb"
    secondary: str | None = None  # None: same as the accent
    header: str | None = None
    footer: str | None = None
    heading_font: str = ""
    body_font: str = ""
    shape: str = "soft"
    cards: str = "outlined"
    texture: str = "none"
    extra: dict = field(default_factory=dict)


THEMES = {
    theme.key: theme
    for theme in (
        Theme(
            "classic",
            _("Classic"),
            _("Neutral, any setting"),
            accent="#2563eb",
        ),
        Theme(
            "parchment",
            _("Parchment"),
            _("Fantasy, history"),
            hue=78,
            chroma=0.032,
            accent="#92400e",
            secondary="#1e5a7a",
            header="#2b1d12",
            footer="#21160d",
            heading_font="cormorant",
            body_font="lora",
            shape="soft",
            texture="paper",
        ),
        Theme(
            "forest",
            _("Forest"),
            _("Fantasy, nature"),
            hue=155,
            chroma=0.026,
            accent="#15803d",
            secondary="#b45309",
            header="#0f2a1d",
            footer="#0b2016",
            heading_font="cinzel",
            body_font="lora",
            texture="grain",
        ),
        Theme(
            "arcane",
            _("Arcane"),
            _("Magic, mystery"),
            hue=295,
            chroma=0.032,
            accent="#7c3aed",
            secondary="#db2777",
            header="#1a1033",
            footer="#140c28",
            heading_font="cinzel",
            body_font="inter",
            texture="dots",
            cards="raised",
        ),
        Theme(
            "neon",
            _("Neon"),
            _("Cyberpunk, near future"),
            hue=325,
            chroma=0.05,
            accent="#d946ef",
            secondary="#22d3ee",
            header="#0a0612",
            footer="#07040d",
            heading_font="orbitron",
            body_font="rajdhani",
            shape="sharp",
            texture="scanlines",
        ),
        Theme(
            "chrome",
            _("Chrome"),
            _("Science fiction, space"),
            hue=238,
            chroma=0.022,
            accent="#0284c7",
            secondary="#14b8a6",
            header="#0b1a2b",
            footer="#08131f",
            heading_font="oswald",
            body_font="inter",
            shape="sharp",
            texture="grid",
            cards="flat",
        ),
        Theme(
            "brass",
            _("Brass"),
            _("Steampunk, industrial"),
            hue=55,
            chroma=0.03,
            accent="#b45309",
            secondary="#0f766e",
            header="#2a1a0e",
            footer="#21150b",
            heading_font="playfair",
            body_font="source-serif",
            texture="grain",
            cards="raised",
        ),
        Theme(
            "blood",
            _("Blood"),
            _("Horror, gothic"),
            hue=20,
            chroma=0.03,
            accent="#b91c1c",
            secondary="#a16207",
            header="#1a0b0b",
            footer="#130808",
            heading_font="special-elite",
            body_font="source-serif",
            texture="grain",
            shape="sharp",
        ),
        Theme(
            "dust",
            _("Dust"),
            _("Western, post-apocalypse"),
            hue=70,
            chroma=0.036,
            accent="#c2410c",
            secondary="#4d7c0f",
            header="#2b2013",
            footer="#21180e",
            heading_font="oswald",
            body_font="source-serif",
            texture="grain",
        ),
    )
}


def get_theme(key: str | None) -> Theme:
    return THEMES.get(key or "", THEMES[DEFAULT_THEME])


THEME_CHOICES = [(theme.key, theme.label) for theme in THEMES.values()]
