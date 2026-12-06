"""Choices of the "mood" settings besides colours and fonts: background texture, shape, cards.

The values end up as ``data-*`` attributes of <html> (see ``InstanceConfig.html_attrs``) that
frontend/styles/base.css reacts to. Only the keys listed here are ever written to the page.
"""

from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

TEXTURES = {
    "none": _("None"),
    "grain": _("Grain"),
    "paper": _("Paper"),
    "grid": _("Grid"),
    "dots": _("Dots"),
    "scanlines": _("Scan lines"),
}
SHAPES = {
    "sharp": _("Square corners"),
    "soft": _("Soft corners"),
    "round": _("Round corners"),
}
CARDS = {
    "flat": _("Flat"),
    "outlined": _("Outlined"),
    "raised": _("Raised"),
}
# How much of the page colour covers the background image (see frontend/styles/base.css).
VEILS = {
    # With a context: "Light" is also the light mode of the preview, "Medium" a fuzzy match of "Media".
    "light": pgettext_lazy("background veil", "Light"),
    "medium": pgettext_lazy("background veil", "Medium"),
    "strong": pgettext_lazy("background veil", "Strong"),
}
DEFAULT_VEIL = "medium"

# How the banner image fills the banner, and which part of it stays in view (see base.css).
BANNER_FITS = {
    "cover": pgettext_lazy("banner image fit", "Fill (cropped)"),
    "contain": pgettext_lazy("banner image fit", "Whole image"),
    "stretch": pgettext_lazy("banner image fit", "Stretched"),
    "tile": pgettext_lazy("banner image fit", "Tiled"),
}
DEFAULT_BANNER_FIT = "cover"
BANNER_POSITIONS = {
    "top": pgettext_lazy("banner image position", "Top"),
    "center": pgettext_lazy("banner image position", "Centre"),
    "bottom": pgettext_lazy("banner image position", "Bottom"),
}
DEFAULT_BANNER_POSITION = "center"


def _choices(options):
    return [("", _("Follow the theme"))] + list(options.items())


def texture_choices():
    return _choices(TEXTURES)


def shape_choices():
    return _choices(SHAPES)


def card_choices():
    return _choices(CARDS)


def veil_choices():
    return list(VEILS.items())


def banner_fit_choices():
    return list(BANNER_FITS.items())


def banner_position_choices():
    return list(BANNER_POSITIONS.items())
