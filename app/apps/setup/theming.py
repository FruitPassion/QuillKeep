"""Turns a theme and the colour settings of an instance into the CSS variables of the site.

The stylesheets define the default ("classic") look. What is generated here is a small block put in
``<head>`` after them: a secondary colour scale, greys tinted by the theme, bars (header, footer),
and the few colours that were fixed blue (chips, badges, buttons, focus ring). Text colours are
always picked for contrast, so no combination of colours chosen in the admin gives unreadable text.
"""

import math

from .ambiance import CARDS, DEFAULT_VEIL, SHAPES, TEXTURES, VEILS
from .fonts import FONTS, font_face_css
from .page_types import clean_overrides, type_rules
from .palette import (
    STEPS,
    _oklch_to_hex,
    normalize_hex,
    palette_from_hex,
)
from .themes import DEFAULT_THEME, Theme

# Same keys as the --neutral-* variables of the stylesheets: low steps are surfaces, high steps
# are text. The scale runs from dark to light in the dark mode, and the other way round in the
# light mode, so that "neutral-100" is a card in both.
NEUTRAL_STEPS = (
    "50", "75", "100", "150", "200", "250", "300", "350", "400",
    "450", "500", "600", "650", "700", "750", "800", "900",
)  # fmt: skip
_LIGHTNESS = {
    "dark": (
        0.175, 0.19, 0.215, 0.235, 0.255, 0.275, 0.31, 0.335, 0.55,
        0.68, 0.77, 0.83, 0.88, 0.92, 0.95, 0.97, 1.0,
    ),
    "light": (
        0.985, 0.978, 0.968, 0.955, 0.925, 0.905, 0.87, 0.84, 0.70,
        0.55, 0.45, 0.38, 0.32, 0.27, 0.23, 0.19, 0.15,
    ),
}  # fmt: skip

# The bars when neither the theme nor the settings colour them: frontend/styles/base.css (--bg-header,
# --bg-footer). The admin shows them on the colour fields that are left empty.
DEFAULT_HEADER = "#0f1218"
DEFAULT_FOOTER = "#0d1016"
WHITE = "#ffffff"
NEAR_WHITE = "#f6f7fb"
NEAR_BLACK = "#0b0c10"
MIN_TEXT_CONTRAST = 4.5
MIN_UI_CONTRAST = 3.0

SELECTORS = {
    "dark": 'html:root:not([data-theme="light"])',
    "light": 'html[data-theme="light"]:root',
}


# ------------------------------------------------------------------ colour maths


def luminance(color: str) -> float:
    """Relative luminance of ``#rrggbb`` (WCAG)."""
    channels = []
    for part in (color[1:3], color[3:5], color[5:7]):
        value = int(part, 16) / 255
        channels.append(
            value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        )
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(first: str, second: str) -> float:
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def readable_on(
    background: str, light: str = NEAR_WHITE, dark: str = NEAR_BLACK
) -> str:
    """The better of a light and a dark text colour for ``background``."""
    return light if contrast(light, background) >= contrast(dark, background) else dark


def _tinted(lightness: float, chroma: float, hue_degrees: float) -> str:
    # Less tint towards white and black, where it would only look dirty.
    taper = max(0.4, 1 - abs(lightness - 0.5) * 1.0)
    return _oklch_to_hex(lightness, chroma * taper, math.radians(hue_degrees))


def neutral_scale(hue: float, chroma: float, mode: str) -> dict[str, str]:
    """``{"50": "#…", …, "900": "#…"}``: the greys of one mode, tinted with ``hue`` and ``chroma``."""
    # Dark greys need more chroma than light ones to read as tinted at all.
    chroma *= 1.6 if mode == "dark" else 1.0
    return {
        step: _tinted(lightness, chroma, hue)
        for step, lightness in zip(NEUTRAL_STEPS, _LIGHTNESS[mode])
    }


def _first_readable(palette: dict, background: str, minimum: float, order) -> str:
    """The first step of ``palette`` (in ``order``) that reads on ``background``, else the best one."""
    best = max(order, key=lambda step: contrast(palette[step], background))
    for step in order:
        if contrast(palette[step], background) >= minimum:
            return palette[step]
    return palette[best]


def _mix(first: str, percent: int, second: str) -> str:
    return f"color-mix(in srgb, {first} {percent}%, {second})"


# ------------------------------------------------------------------ what the page uses


class Inputs:
    """The effective colours of an instance, already resolved (settings > theme > defaults)."""

    def __init__(
        self,
        theme: Theme,
        accent: str,
        secondary: str,
        header: str | None,
        footer: str | None,
        heading_font: str = "",
        body_font: str = "",
        texture: str = "",
        shape: str = "",
        cards: str = "",
        type_colors: dict | None = None,
        veil: str = DEFAULT_VEIL,
        fonts: dict | None = None,
    ):
        self.fonts = FONTS if fonts is None else fonts
        self.type_colors = clean_overrides(type_colors)
        self.veil = veil
        self.texture = texture
        self.shape = shape
        self.cards = cards
        self.heading_font = heading_font
        self.body_font = body_font
        self.theme = theme
        self.accent = accent
        self.secondary = secondary
        self.header = header
        self.footer = footer
        self.accent_scale = palette_from_hex(accent)
        self.secondary_scale = palette_from_hex(secondary)

    @property
    def tinted(self) -> bool:
        """Whether the greys come from the theme (everything but the classic look)."""
        return self.theme.key != DEFAULT_THEME

    @property
    def html_attributes(self) -> dict[str, str]:
        """``data-*`` attributes for <html>; none for the classic look, which stays as it was."""
        attributes = {}
        if self.tinted or self.texture not in ("", "none"):
            attributes["data-texture"] = self.texture
        if self.tinted or self.shape != "soft":
            attributes["data-shape"] = self.shape
        if self.tinted or self.cards != "outlined":
            attributes["data-cards"] = self.cards
        if self.tinted or self.type_colors:
            attributes["data-type-colors"] = ""
        return attributes

    @property
    def has_secondary(self) -> bool:
        return self.secondary != self.accent

    def attributes(self, background: bool = False) -> dict[str, str]:
        """Every ``data-*`` attribute <html> carries for the stylesheet (see templates/base.html)."""
        attributes = dict(self.html_attributes)
        if self.has_secondary:
            attributes["data-secondary"] = ""
        if background:
            attributes["data-bg-image"] = ""
            attributes["data-bg-veil"] = self.veil
        return attributes

    def bar(self, which: str, mode: str) -> str | None:
        explicit = self.header if which == "header" else self.footer
        if explicit:
            return explicit
        if not self.tinted:
            return None
        lightness = 0.17 if which == "header" else 0.145
        return _tinted(lightness, self.theme.chroma * 1.3, self.theme.hue)


def build_inputs(theme: Theme, primary: str | None, secondary: str | None,
                 header: str | None, footer: str | None,
                 heading_font: str | None = None, body_font: str | None = None,
                 texture: str | None = None, shape: str | None = None,
                 cards: str | None = None, type_colors: dict | None = None,
                 veil: str | None = None, fonts: dict | None = None) -> Inputs:  # fmt: skip
    accent = normalize_hex(primary) or theme.accent
    catalog = (
        FONTS if fonts is None else fonts
    )  # the fonts of the instance, and the uploaded ones
    return Inputs(
        theme,
        accent,
        normalize_hex(secondary) or theme.secondary or accent,
        normalize_hex(header) or theme.header,
        normalize_hex(footer) or theme.footer,
        heading_font if heading_font in catalog else theme.heading_font,
        body_font if body_font in catalog else theme.body_font,
        texture if texture in TEXTURES else theme.texture,
        shape if shape in SHAPES else theme.shape,
        cards if cards in CARDS else theme.cards,
        type_colors,
        veil if veil in VEILS else DEFAULT_VEIL,
        catalog,
    )


def effective_colors(inputs: Inputs) -> dict[str, str]:
    """The colour each colour field of the form stands for when it is left empty (or filled)."""
    return {
        "primary_color": inputs.accent,
        "secondary_color": inputs.secondary,
        "header_color": inputs.bar("header", "dark") or DEFAULT_HEADER,
        "footer_color": inputs.bar("footer", "dark") or DEFAULT_FOOTER,
    }


def page_color(inputs: Inputs, mode: str) -> str:
    """The background of the page in ``mode``."""
    if not inputs.tinted:
        return "#111318" if mode == "dark" else NEAR_WHITE
    scale = neutral_scale(inputs.theme.hue, inputs.theme.chroma, mode)
    return scale["75"] if mode == "dark" else scale["50"]


def secondary_for_ui(inputs: Inputs, mode: str) -> str:
    """The step of the secondary scale that stands out enough on the page in ``mode``."""
    order = (
        ("300", "400", "500", "600") if mode == "dark" else ("600", "700", "800", "900")
    )
    return _first_readable(
        inputs.secondary_scale, page_color(inputs, mode), MIN_UI_CONTRAST, order
    )


def _bar_variables(inputs: Inputs, mode: str) -> dict[str, str]:
    variables = {}
    for which in ("header", "footer"):
        background = inputs.bar(which, mode)
        if not background:
            continue
        text = readable_on(background)
        muted = _mix(text, 62, background)
        variables[f"--bg-{which}"] = background
        variables[f"--{which}-fg"] = text
        variables[f"--{which}-muted"] = muted
    if "--header-fg" in variables:
        variables["--text-on-dark"] = variables["--header-fg"]
    return variables


def _surface_variables(inputs: Inputs, mode: str) -> dict[str, str]:
    """Greys and the components that were fixed blue, for a tinted theme."""
    theme, scale = (
        inputs.theme,
        neutral_scale(inputs.theme.hue, inputs.theme.chroma, mode),
    )
    variables = {f"--neutral-{step}": value for step, value in scale.items()}
    page = scale["75"] if mode == "dark" else scale["50"]
    accent = inputs.accent_scale
    if mode == "light":
        variables["--white"] = _tinted(0.995, theme.chroma, theme.hue)
        variables["--black"] = _tinted(0.14, theme.chroma, theme.hue)
        variables["--bg"] = variables["--white"]
        variables["--text"] = variables["--black"]
    link_order = (
        ("300", "400", "500", "600") if mode == "dark" else ("600", "700", "800", "900")
    )
    variables["--link-color"] = _first_readable(
        accent, page, MIN_TEXT_CONTRAST, link_order
    )
    button = accent["600"]
    variables["--primary-500"] = button
    variables["--primary-600"] = accent["700"]
    variables["--btn-fg"] = readable_on(button, WHITE)
    # Chips and badges: a wash of the accent on the card colour.
    card = "var(--neutral-100)"
    variables["--chip-bg"] = _mix(accent["500"], 14, card)
    variables["--chip-border"] = _mix(accent["500"], 34, "var(--neutral-200)")
    variables["--chip-hover-bg"] = _mix(accent["500"], 24, card)
    variables["--type-badge-bg"] = variables["--chip-bg"]
    variables["--type-badge-border"] = variables["--chip-border"]
    variables["--mini-dot-ring"] = page
    variables["--shadow-focus-ring"] = (
        f"0 0 0 3px {_mix(accent['500'], 45, 'transparent')}"
    )
    return variables


def mode_variables(inputs: Inputs, mode: str) -> dict[str, str]:
    variables = _surface_variables(inputs, mode) if inputs.tinted else {}
    variables.update(_bar_variables(inputs, mode))
    variables["--secondary-ui"] = secondary_for_ui(inputs, mode)
    return variables


def _block(selector: str, variables: dict[str, str]) -> str:
    body = "".join(f"{name}:{value};" for name, value in variables.items())
    return f"{selector}{{{body}}}"


def theme_css(inputs: Inputs) -> str:
    """The CSS to put in a ``<style>`` after the stylesheets (hexadecimal and CSS-safe only)."""
    # The accent scale lives here too (not in a <style> of its own) so that the live preview of the
    # admin, which only swaps this block, sees the accent change.
    shared = {f"--accent-{step}": inputs.accent_scale[step] for step in STEPS}
    shared.update(
        {f"--secondary-{step}": inputs.secondary_scale[step] for step in STEPS}
    )
    for name, key in (
        ("--font-heading", inputs.heading_font),
        ("--font-body", inputs.body_font),
    ):
        if key in inputs.fonts:
            shared[name] = inputs.fonts[key].stack
    # An uploaded font is declared where it is used (the ones of the instance come with the stylesheet).
    faces = [
        font_face_css(inputs.fonts[key])
        for key in dict.fromkeys((inputs.heading_font, inputs.body_font))
        if key in inputs.fonts and inputs.fonts[key].custom
    ]
    blocks = [*faces, _block("html:root", shared)]
    for mode, selector in SELECTORS.items():
        variables = mode_variables(inputs, mode)
        if variables:
            blocks.append(_block(selector, variables))
        blocks.extend(type_rules(selector, mode, inputs.type_colors))
    return "\n".join(blocks)


# ------------------------------------------------------------------ miniatures


def preview_colors(theme: Theme, mode: str) -> dict[str, str]:
    """The few colours of the miniature of ``theme`` in the theme picker (a mini page)."""
    inputs = build_inputs(theme, None, None, None, None)
    variables = mode_variables(inputs, mode)
    scale = neutral_scale(theme.hue, theme.chroma, mode) if inputs.tinted else {}
    dark = mode == "dark"
    page = page_color(inputs, mode)
    card = scale.get("100") or ("#141821" if dark else "#f4f4f5")
    text = scale.get("900" if dark else "800") or ("#ffffff" if dark else "#18181b")
    header = variables.get("--bg-header") or "#0f1218"
    button = inputs.accent_scale["600"]
    return {
        "page": page,
        "card": card,
        "text": text,
        "header": header,
        "header_text": variables.get("--header-fg") or NEAR_WHITE,
        "accent": button,
        "button_text": readable_on(button, WHITE),
        "secondary": variables["--secondary-ui"],
    }


# ------------------------------------------------------------------ checks


def contrast_issues(inputs: Inputs) -> list[str]:
    """Combinations that would still be hard to read, as messages for the administrator.

    Text colours and the link and secondary colours are picked automatically for contrast, so this
    only reports a colour for which no lightness of the scale stands out on the page.
    """
    from django.utils.translation import gettext as _

    issues = []
    for mode in ("dark", "light"):
        shown = _("dark") if mode == "dark" else _("light")
        page = page_color(inputs, mode)
        if contrast(secondary_for_ui(inputs, mode), page) < MIN_UI_CONTRAST:
            issues.append(
                _("The secondary colour is hard to see on the %(mode)s background.")
                % {"mode": shown}
            )
        if (
            contrast(inputs.accent_scale["600"], page) < 1.5
            and contrast(inputs.accent_scale["300"], page) < 1.5
        ):
            issues.append(
                _("The accent colour is hard to see on the %(mode)s background.")
                % {"mode": shown}
            )
    return issues
