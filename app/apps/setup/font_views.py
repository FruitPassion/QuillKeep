"""Upload and removal of the fonts of the administrator (from the font pickers of the settings form).

A font is a file of its own, not a setting: it is stored as soon as it is sent, and the form only
chooses it (or not). Both views answer JSON for frontend/admin/font-upload.js.
"""

from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST

from .fonts import (
    CUSTOM_PREFIX,
    MAX_CUSTOM_FONTS,
    all_fonts,
    font_face_css,
    font_name_from_filename,
    validate_font_upload,
)
from .models import CustomFont, InstanceSettings
from .widgets import font_card_context

FONT_FIELDS = ("heading_font", "body_font")


def _error(message, status=400):  # not 404: see font_delete
    return JsonResponse({"error": str(message)}, status=status)


@require_POST
def font_upload(request):
    upload = request.FILES.get("file")
    if upload is None:
        return _error("No file.")
    try:
        validate_font_upload(upload)
    except ValidationError as error:
        return _error(error.messages[0])
    if CustomFont.objects.count() >= MAX_CUSTOM_FONTS:
        from django.utils.translation import gettext as _

        return _error(_("Too many fonts: delete one first."))
    row = CustomFont.objects.create(
        name=font_name_from_filename(upload.name), file=upload
    )
    key = f"{CUSTOM_PREFIX}{row.pk}"
    font = all_fonts()[key]
    context = {
        "value": key,
        "label": font.label,
        "selected": False,
        "disabled": False,
        "font": font_card_context(font),
    }
    return JsonResponse(
        {
            "key": key,
            "css": font_face_css(font),
            "cards": {
                field: render_to_string(
                    "setup/widgets/font_card.html", {**context, "name": field}
                )
                for field in FONT_FIELDS
            },
        }
    )


@require_POST
def font_delete(request, pk):
    row = CustomFont.objects.filter(pk=pk).first()
    if row is None:
        # Already gone (another tab): deleting is idempotent. A 404 would also be turned into a
        # redirect to the language-prefixed URL by LocaleMiddleware.
        return JsonResponse({"ok": True})
    key = f"{CUSTOM_PREFIX}{row.pk}"
    # A setting that pointed to it goes back to following the theme.
    settings_row = InstanceSettings.objects.filter(pk=1).first()
    if settings_row:
        for field in FONT_FIELDS:
            if getattr(settings_row, field) == key:
                setattr(settings_row, field, "")
        settings_row.save(update_fields=list(FONT_FIELDS))
    row.file.delete(save=False)
    row.delete()
    return JsonResponse({"ok": True})
