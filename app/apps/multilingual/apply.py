"""Puts the translations of a language into model instances, in place."""

from . import registry


def _related_instances(instances):
    """The instances and everything reachable through the relations already loaded
    (``select_related``, or a foreign key read before): their texts are shown too."""
    seen, found, stack = set(), [], list(instances)
    while stack:
        obj = stack.pop()
        if obj is None or id(obj) in seen:
            continue
        seen.add(id(obj))
        found.append(obj)
        stack.extend(obj._state.fields_cache.values())
    return found


def apply_translations(instances, language: str) -> None:
    """For each instance of a registered model: its texts in ``language`` replace the main ones.

    The texts of the main language are kept in ``_mt_original`` (see ``signals``), and
    ``translation_missing`` says that the main text of the ``primary`` field is shown for lack of
    a translation. One query per model, whatever the number of instances.
    """
    from django.contrib.contenttypes.models import ContentType

    from .models import Translation

    by_model = {}
    for obj in _related_instances(instances):
        if (
            obj.pk is not None
            and getattr(obj, "_mt_language", None) != language
            and registry.spec_for(type(obj))
        ):
            by_model.setdefault(type(obj), []).append(obj)

    for model, objs in by_model.items():
        spec = registry.spec_for(model)
        rows = dict(
            Translation.objects.filter(
                content_type=ContentType.objects.get_for_model(model),
                language=language,
                object_id__in={obj.pk for obj in objs},
            ).values_list("object_id", "data")
        )
        for obj in objs:
            texts = rows.get(obj.pk) or {}
            original = {}
            for name in spec.fields:
                # A field that was deferred is not loaded: leave it, reading it later is the
                # main language.
                if name in obj.__dict__ and texts.get(name):
                    original[name] = obj.__dict__[name]
                    obj.__dict__[name] = texts[name]
            if original:
                obj._mt_original = original
            obj._mt_language = language
            obj.translation_missing = bool(
                spec.primary
                and obj.__dict__.get(spec.primary)
                and not texts.get(spec.primary)
            )
