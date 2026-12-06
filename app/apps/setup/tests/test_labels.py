from django.apps import apps
from django.test import SimpleTestCase
from django.utils import translation

PROJECT_APPS = (
    "accounts",
    "timeline",
    "campaigns",
    "core",
    "maps",
    "multilingual",
    "notifications",
    "pages",
    "setup",
)
# Maintained by django-mptt: never shown in a form.
TECHNICAL = {"lft", "rght", "tree_id", "level"}


def project_models():
    for label in PROJECT_APPS:
        yield from apps.get_app_config(label).get_models()


class LabelTests(SimpleTestCase):
    """Names that the admin shows must be translatable: Django's own defaults
    ("Calendar entrys", "Is published") are English only."""

    def test_every_model_names_itself(self):
        for model in project_models():
            meta = model._meta
            for attr in ("verbose_name", "verbose_name_plural"):
                self.assertIn(attr, meta.original_attrs, f"{meta.label}.{attr}")

    def test_every_field_has_a_label(self):
        missing = [
            f"{model._meta.label}.{field.name}"
            for model in project_models()
            for field in model._meta.get_fields()
            if hasattr(field, "_verbose_name")
            and field.concrete
            and not field.auto_created
            and field.name not in TECHNICAL
            and not field._verbose_name
        ]
        self.assertEqual(missing, [])

    def test_they_come_out_in_french(self):
        from timeline.models import CalendarEntry

        with translation.override("fr"):
            self.assertEqual(
                str(CalendarEntry._meta.verbose_name_plural), "Entrées du calendrier"
            )
            self.assertEqual(
                str(CalendarEntry._meta.get_field("page").verbose_name), "Page"
            )
