from django import forms

from . import theming
from .themes import THEMES


class ThemePicker(forms.RadioSelect):
    """The themes as cards, each with a miniature of the site in its dark and light modes."""

    template_name = "setup/widgets/theme_picker.html"

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context["widget"]["themes"] = {
            key: {
                "dark": theming.preview_colors(theme, "dark"),
                "light": theming.preview_colors(theme, "light"),
                "genres": theme.genres,
                "accent": theme.accent,
            }
            for key, theme in THEMES.items()
        }
        return context


def font_card_context(font) -> dict:
    """What the card of a font needs (see widgets/font_card.html)."""
    from .fonts import CUSTOM_PREFIX

    return {
        "stack": font.stack,
        "kind": font.kind,
        "custom": font.custom,
        "pk": font.key.removeprefix(CUSTOM_PREFIX) if font.custom else "",
    }


class FontPicker(forms.RadioSelect):
    """The fonts as cards showing a sample in the font itself.

    The last card adds a font of one's own (see setup.font_views, frontend/admin/font-upload.js).
    """

    template_name = "setup/widgets/font_picker.html"

    def get_context(self, name, value, attrs):
        from .fonts import all_fonts, font_face_css

        fonts = all_fonts()
        context = super().get_context(name, value, attrs)
        context["widget"]["fonts"] = {
            key: font_card_context(font) for key, font in fonts.items()
        }
        # The samples of the cards need the uploaded fonts declared on the page.
        context["widget"]["faces"] = "".join(
            font_face_css(font) for font in fonts.values() if font.custom
        )
        context["widget"]["can_upload"] = not (attrs or {}).get("disabled")
        return context
