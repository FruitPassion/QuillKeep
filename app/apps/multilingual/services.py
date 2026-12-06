"""Reading and writing the translations of an object (the admin and the tests use these)."""

from django.conf import settings
from django.contrib.contenttypes.models import ContentType

from setup.services import get_instance_settings

from . import registry
from .models import Translation


def main_language() -> str:
    """The language of the texts stored in the models themselves."""
    return get_instance_settings().default_language


def other_languages() -> list[tuple[str, str]]:
    """``(code, name)`` of the languages that a text can be translated into."""
    main = main_language()
    return [(code, name) for code, name in settings.LANGUAGES if code != main]


def _key(obj, language: str) -> dict:
    return {
        "content_type": ContentType.objects.get_for_model(type(obj)),
        "object_id": obj.pk,
        "language": language,
    }


def texts_of(obj, language: str) -> dict[str, str]:
    """The stored translation of ``obj`` into ``language`` ({} if there is none)."""
    row = Translation.objects.filter(**_key(obj, language)).first()
    return dict(row.data) if row else {}


def store(obj, language: str, texts: dict[str, str]) -> None:
    """Saves the translation of ``obj`` into ``language``.

    Only the translatable fields are kept, and an empty text is not stored (it falls back to the
    main language). The row goes when nothing is left.
    """
    spec = registry.spec_for(type(obj))
    if spec is None:
        raise ValueError(f"{type(obj).__name__} has no translatable field")
    if language not in dict(settings.LANGUAGES):
        raise ValueError(f"Unknown language: {language}")
    data = {
        name: text
        for name, text in texts.items()
        if name in spec.fields and text and text.strip()
    }
    key = _key(obj, language)
    if not data:
        Translation.objects.filter(**key).delete()
        return
    Translation.objects.update_or_create(**key, defaults={"data": data})
