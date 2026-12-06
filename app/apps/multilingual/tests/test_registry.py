from django.db import models
from django.test import SimpleTestCase

from multilingual import registry


class RegistryTests(SimpleTestCase):
    def test_every_entry_names_real_text_fields(self):
        for model in registry.registered_models():
            spec = registry.spec_for(model)
            for name in spec.fields:
                field = model._meta.get_field(name)
                self.assertIsInstance(
                    field, (models.CharField, models.TextField), f"{model} {name}"
                )
                self.assertNotIsInstance(field, models.SlugField)
            if spec.primary:
                self.assertIn(spec.primary, spec.fields)

    def test_slugs_are_never_translated(self):
        for model in registry.registered_models():
            self.assertNotIn("slug", registry.spec_for(model).fields)

    def test_models_that_get_translated_on_read_use_the_translating_managers(self):
        from multilingual.query import TranslatableQuerySetMixin

        for model in registry.registered_models():
            if model._meta.label_lower == "setup.instancesettings":
                continue  # read by hand (setup.services)
            self.assertEqual(model._meta.base_manager_name, "objects", model)
            self.assertIsInstance(
                model._default_manager.all(), TranslatableQuerySetMixin, model
            )
            self.assertIsInstance(
                model._base_manager.all(), TranslatableQuerySetMixin, model
            )
