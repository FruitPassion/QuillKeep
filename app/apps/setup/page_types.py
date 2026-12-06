"""Colour and icon of each type of page (character, place, item...).

A type shows its colour on its badge, its navigation entry and its cards, and its icon in the
navigation for pages that have none of their own. The default colours are spread around the colour
wheel and adapted to each mode (lighter on dark, deeper on light); an instance can set its own per
type (``InstanceSettings.type_colors``). They apply to every theme but the classic look, which keeps
its single colour unless the instance sets some.
"""

import math
from dataclasses import dataclass

from .palette import _oklch_to_hex, normalize_hex


@dataclass(frozen=True)
class PageType:
    key: str  # value of Page.type
    icon: str  # Font Awesome classes
    hue: float  # OKLCH hue in degrees


PAGE_TYPES = {
    t.key: t
    for t in (
        PageType("person", "fa-solid fa-user", 255),
        PageType("place", "fa-solid fa-location-dot", 150),
        PageType("item", "fa-solid fa-cube", 85),
        PageType("org", "fa-solid fa-building-columns", 305),
        PageType("event", "fa-solid fa-calendar-day", 25),
        PageType("creature", "fa-solid fa-paw", 175),
        PageType("faction", "fa-solid fa-flag", 345),
        PageType("power", "fa-solid fa-wand-sparkles", 285),
        PageType("tech", "fa-solid fa-microchip", 205),
    )
}


def default_color(key: str, mode: str) -> str:
    hue = PAGE_TYPES[key].hue
    lightness, chroma = (0.76, 0.12) if mode == "dark" else (0.50, 0.14)
    return _oklch_to_hex(lightness, chroma, math.radians(hue))


def clean_overrides(raw) -> dict[str, str]:
    """The colours an instance set, keeping only known types and valid ``#rrggbb`` values."""
    if not isinstance(raw, dict):
        return {}
    cleaned = {}
    for key, value in raw.items():
        color = normalize_hex(value)
        if key in PAGE_TYPES and color:
            cleaned[key] = color
    return cleaned


def type_rules(selector: str, mode: str, overrides: dict[str, str]) -> list[str]:
    """CSS rules ``<selector> .type-person{--type-color:#…}`` for one mode."""
    return [
        f"{selector} .type-{key}{{--type-color:{overrides.get(key) or default_color(key, mode)}}}"
        for key in PAGE_TYPES
    ]
