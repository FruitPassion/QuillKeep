"""Editing the translations from the admin, next to the texts they translate.

For each language other than the main one, the form of a translatable object gets one field per
translatable text: ``tr_fr_title``, ``tr_fr_content_md``... They are made on the fly (the
languages are those of ``settings.LANGUAGES``), read from and saved to ``Translation`` rows, and
only exist while the multilingual module is on. The same goes for the rows of an inline (the
months of a calendar, the markers of a map): their translations are columns of the row.

Not a generic inline: Django has no inline within an inline, and several of these models are
edited only as rows of another.
"""

from django import forms
from django.contrib.admin.utils import flatten_fieldsets
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _
from unfold.widgets import UnfoldAdminTextareaWidget, UnfoldAdminTextInputWidget

from core.widgets import MarkdownEditorWidget
from setup.modules import MULTILINGUAL, is_enabled

from . import registry
from .models import Translation
from .services import other_languages, store, texts_of


def field_name(code: str, field: str) -> str:
    """Name of the form field holding ``field`` in language ``code``."""
    return f"tr_{code.replace('-', '_')}_{field}"


def languages_for(request, model) -> list[tuple[str, str]]:
    """The languages to offer for ``model`` (none while the module is off)."""
    if registry.spec_for(model) is None or not is_enabled(MULTILINGUAL, request):
        return []
    return other_languages()


def _form_field(model, name: str, language_name: str) -> forms.CharField:
    source = model._meta.get_field(name)
    label = f"{capfirst(source.verbose_name)} ({language_name})"
    if isinstance(source, models.TextField):
        widget = (
            MarkdownEditorWidget
            if name.endswith("_md")
            else UnfoldAdminTextareaWidget(attrs={"rows": 3})
        )
        return forms.CharField(label=label, required=False, widget=widget)
    return forms.CharField(
        label=label,
        required=False,
        max_length=source.max_length,
        widget=UnfoldAdminTextInputWidget,
    )


class TranslationFormMixin:
    """Gives a model form the fields of its translations (see ``translated_form``)."""

    translation_languages: tuple[str, ...] = ()
    translation_fields: tuple[str, ...] = ()

    def __init__(self, *args, translations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk is None:
            return
        if translations is None:  # a form alone: one query
            translations = {
                code: texts_of(self.instance, code)
                for code in self.translation_languages
            }
        for code in self.translation_languages:
            texts = translations.get((self.instance.pk, code)) or translations.get(
                code, {}
            )
            for name in self.translation_fields:
                self.initial.setdefault(field_name(code, name), texts.get(name, ""))

    def save_translations(self) -> None:
        """Stores the texts typed for each language (those of the fields not offered stay)."""
        changed = set(self.changed_data)
        for code in self.translation_languages:
            names = {name: field_name(code, name) for name in self.translation_fields}
            if not changed.intersection(names.values()):
                continue
            texts = texts_of(self.instance, code)
            texts.update(
                {
                    name: self.cleaned_data.get(typed, "")
                    for name, typed in names.items()
                }
            )
            store(self.instance, code, texts)


def translated_form(form, model, languages, offered):
    """``form`` with a field for each of the ``offered`` texts in each of the ``languages``."""
    declared = {
        field_name(code, name): _form_field(model, name, language_name)
        for code, language_name in languages
        for name in offered
    }
    return type(
        form.__name__,
        (TranslationFormMixin, form),
        {
            **declared,
            "translation_languages": tuple(code for code, _name in languages),
            "translation_fields": tuple(offered),
        },
    )


class TranslationFormSetMixin:
    """For the rows of an inline: their translations are read in one query, saved with the rows."""

    def get_form_kwargs(self, index):
        kwargs = super().get_form_kwargs(index)
        kwargs["translations"] = self._all_translations()
        return kwargs

    def _all_translations(self) -> dict:
        if not hasattr(self, "_translations_cache"):
            rows = Translation.objects.filter(
                content_type=ContentType.objects.get_for_model(self.model),
                language__in=self.form.translation_languages,
                object_id__in=[obj.pk for obj in self.get_queryset()],
            ).values_list("object_id", "language", "data")
            self._translations_cache = {(pk, code): data for pk, code, data in rows}
        return self._translations_cache

    def save(self, commit=True):
        saved = super().save(commit)
        if commit:
            deleted = set(self.deleted_forms)
            for form in self.forms:
                if form.instance.pk and form not in deleted and form.is_valid():
                    form.save_translations()
        return saved


def translated_formset(formset, model, languages, offered):
    form = translated_form(formset.form, model, languages, offered)
    return type(formset.__name__, (TranslationFormSetMixin, formset), {"form": form})


def _without(fields, names):
    """``fields`` of a fieldset (names, or tuples of names for a row) minus ``names``."""
    kept = []
    for item in fields:
        if isinstance(item, (list, tuple)):
            if row := _without(item, names):
                kept.append(tuple(row))
        elif item not in names:
            kept.append(item)
    return kept


class TranslationAdminMixin:
    """For a ``ModelAdmin`` of a model of the registry: adds the translations to its form.

    Put it before ``ModelAdmin`` in the bases. The translations are one more tab or section per
    language; ``translation_fieldset_classes`` sets how they are shown.
    """

    translation_fieldset_classes = ("collapse",)

    def translatable_fields(self, request, obj=None) -> list[str]:
        """The texts that can be translated here (a subclass may leave some out)."""
        return list(registry.spec_for(self.model).fields)

    def _translation_setup(self, request, obj=None):
        languages = languages_for(request, self.model)
        offered = self.translatable_fields(request, obj) if languages else []
        return languages, offered

    def get_form(self, request, obj=None, change=False, **kwargs):
        languages, offered = self._translation_setup(request, obj)
        if not languages:
            return super().get_form(request, obj, change=change, **kwargs)
        own = {field_name(code, name) for code, _name in languages for name in offered}
        if "fields" not in kwargs:
            kwargs["fields"] = flatten_fieldsets(self.get_fieldsets(request, obj))
        if (
            kwargs["fields"] is not None
        ):  # None: all the fields of the model, asked by Django
            kwargs["fields"] = _without(kwargs["fields"], own)
        form = super().get_form(request, obj, change=change, **kwargs)
        return translated_form(form, self.model, languages, offered)

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        languages, offered = self._translation_setup(request, obj)
        if not languages:
            return fieldsets
        own = {field_name(code, name) for code, _name in languages for name in offered}
        fieldsets = [
            (title, {**options, "fields": _without(options.get("fields", ()), own)})
            for title, options in fieldsets
        ]
        for code, language_name in languages:
            fieldsets.append(
                (
                    _("Translation: %(language)s") % {"language": language_name},
                    {
                        "fields": [field_name(code, name) for name in offered],
                        "classes": list(self.translation_fieldset_classes),
                    },
                )
            )
        return fieldsets

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if isinstance(form, TranslationFormMixin):
            form.save_translations()


class TranslationInlineMixin:
    """For an inline of a model of the registry: the translations are columns of each row."""

    def get_fields(self, request, obj=None):
        fields = list(super().get_fields(request, obj))
        languages = languages_for(request, self.model)
        if not languages:
            return fields
        offered = registry.spec_for(self.model).fields
        own = [field_name(code, name) for code, _name in languages for name in offered]
        return [f for f in fields if f not in own] + own

    def get_formset(self, request, obj=None, **kwargs):
        languages = languages_for(request, self.model)
        if not languages:
            return super().get_formset(request, obj, **kwargs)
        offered = list(registry.spec_for(self.model).fields)
        own = {field_name(code, name) for code, _name in languages for name in offered}
        if "fields" not in kwargs:
            kwargs["fields"] = flatten_fieldsets(self.get_fieldsets(request, obj))
        if kwargs["fields"] is not None:
            kwargs["fields"] = _without(kwargs["fields"], own)
        formset = super().get_formset(request, obj, **kwargs)
        return translated_formset(formset, self.model, languages, offered)


__all__ = [
    "TranslationAdminMixin",
    "TranslationInlineMixin",
    "field_name",
    "languages_for",
    "translated_form",
]
