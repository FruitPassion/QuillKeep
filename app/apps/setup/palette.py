"""Colour scale (50 → 950) derived from the single accent colour of an instance.

The colour chosen by the administrator is the ``600`` step (the one used for links and primary
buttons); lighter steps are mixed towards white and darker ones towards black in the OKLCH space,
which keeps the hue and a perceptually even progression. Out-of-gamut results are brought back by
lowering the chroma, never by shifting the hue.
"""

import math
import re

STEPS = ("50", "100", "200", "300", "400", "500", "600", "700", "800", "900", "950")

# Position of each step relative to the anchor (600): > 0 goes towards white, < 0 towards black.
_MIX = {
    "50": 0.95,
    "100": 0.88,
    "200": 0.75,
    "300": 0.58,
    "400": 0.38,
    "500": 0.17,
    "600": 0.0,
    "700": -0.18,
    "800": -0.38,
    "900": -0.58,
    "950": -0.76,
}

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})(?:[0-9a-fA-F]{2})?$")


def normalize_hex(value) -> str | None:
    """Return ``value`` as ``#rrggbb`` (lower case, alpha dropped), or ``None`` if it is not a colour."""
    match = _HEX_RE.match((value or "").strip())
    return f"#{match.group(1).lower()}" if match else None


def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def _hex_to_oklch(value: str) -> tuple[float, float, float]:
    r, g, b = (
        _srgb_to_linear(int(h, 16) / 255) for h in (value[1:3], value[3:5], value[5:7])
    )
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    lightness = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b2 = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return lightness, math.hypot(a, b2), math.atan2(b2, a)


def _oklch_to_linear_rgb(lightness, chroma, hue) -> tuple[float, float, float]:
    a, b = chroma * math.cos(hue), chroma * math.sin(hue)
    l_ = lightness + 0.3963377774 * a + 0.2158037573 * b
    m_ = lightness - 0.1055613458 * a - 0.0638541728 * b
    s_ = lightness - 0.0894841775 * a - 1.2914855480 * b
    l3, m3, s3 = l_**3, m_**3, s_**3
    return (
        4.0767416621 * l3 - 3.3077115913 * m3 + 0.2309699292 * s3,
        -1.2684380046 * l3 + 2.6097574011 * m3 - 0.3413193965 * s3,
        -0.0041960863 * l3 - 0.7034186147 * m3 + 1.7076147010 * s3,
    )


def _in_gamut(rgb, eps=1e-6) -> bool:
    return all(-eps <= c <= 1 + eps for c in rgb)


def _oklch_to_hex(lightness, chroma, hue) -> str:
    lightness = min(max(lightness, 0.0), 1.0)
    rgb = _oklch_to_linear_rgb(lightness, chroma, hue)
    if not _in_gamut(rgb):
        low, high = 0.0, chroma
        for _ in range(24):
            mid = (low + high) / 2
            if _in_gamut(_oklch_to_linear_rgb(lightness, mid, hue)):
                low = mid
            else:
                high = mid
        rgb = _oklch_to_linear_rgb(lightness, low, hue)
    channels = (round(min(max(_linear_to_srgb(c), 0.0), 1.0) * 255) for c in rgb)
    return "#" + "".join(f"{c:02x}" for c in channels)


def palette_from_hex(primary: str) -> dict[str, str]:
    """Return ``{"50": "#…", …, "950": "#…"}`` for ``primary``, which is kept as the ``600`` step.

    Raises ``ValueError`` if ``primary`` is not a hexadecimal colour.
    """
    anchor = normalize_hex(primary)
    if anchor is None:
        raise ValueError(f"Not a hexadecimal colour: {primary!r}")

    lightness, chroma, hue = _hex_to_oklch(anchor)
    palette = {}
    for step in STEPS:
        mix = _MIX[step]
        if mix == 0:
            palette[step] = anchor
        elif mix > 0:
            palette[step] = _oklch_to_hex(
                lightness + (0.985 - lightness) * mix, chroma * (1 - 0.85 * mix), hue
            )
        else:
            palette[step] = _oklch_to_hex(
                lightness * (1 - 0.82 * abs(mix) / 0.76),
                chroma * (1 - 0.3 * abs(mix) / 0.76),
                hue,
            )
    return palette
