from django.test import SimpleTestCase

from setup.palette import STEPS, normalize_hex, palette_from_hex


def _luminance(value: str) -> float:
    r, g, b = (int(h, 16) / 255 for h in (value[1:3], value[3:5], value[5:7]))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


class NormalizeHexTests(SimpleTestCase):
    def test_accepts_hex_with_or_without_hash_and_alpha(self):
        self.assertEqual(normalize_hex("#2563EB"), "#2563eb")
        self.assertEqual(normalize_hex("2563eb"), "#2563eb")
        self.assertEqual(normalize_hex(" #2563EBFF "), "#2563eb")

    def test_rejects_anything_else(self):
        for value in ("", None, "blue", "#fff", "#12345", "#gggggg", "rgb(1,2,3)"):
            self.assertIsNone(normalize_hex(value), value)


class PaletteTests(SimpleTestCase):
    COLORS = (
        "#2563eb",
        "#b91c1c",
        "#16a34a",
        "#7c3aed",
        "#000000",
        "#ffffff",
        "#fde047",
    )

    def test_has_all_steps_as_hex(self):
        palette = palette_from_hex("#2563eb")
        self.assertEqual(tuple(palette), STEPS)
        for value in palette.values():
            self.assertRegex(value, r"^#[0-9a-f]{6}$")

    def test_chosen_colour_is_the_600_step(self):
        for color in self.COLORS:
            self.assertEqual(palette_from_hex(color)["600"], color)

    def test_scale_gets_darker_from_50_to_950(self):
        for color in ("#2563eb", "#b91c1c", "#16a34a", "#7c3aed"):
            palette = palette_from_hex(color)
            luminances = [_luminance(palette[step]) for step in STEPS]
            self.assertEqual(luminances, sorted(luminances, reverse=True), color)

    def test_invalid_colour_raises(self):
        with self.assertRaises(ValueError):
            palette_from_hex("not a colour")
