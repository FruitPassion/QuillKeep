from django.test import TestCase, override_settings
from django.utils import timezone

from setup.models import InstanceSettings


def make_settings(**fields) -> InstanceSettings:
    """The settings row, with the setup marked as done (otherwise every page redirects to /setup/)."""
    row, _created = InstanceSettings.objects.update_or_create(
        pk=1, defaults={"setup_completed_at": timezone.now(), **fields}
    )
    return row


@override_settings(INSTANCE_OVERRIDES={}, LANGUAGE_CODE="en")
class InstanceTestCase(TestCase):
    """Starts from a clean slate: values from the developer's own .env must not leak into tests
    (nor the language of the server: the site is in English unless a test says otherwise)."""


@override_settings(ROOT_URLCONF="quillkeep.urls_multilingual")
class MultilingualTestCase(InstanceTestCase):
    """The multilingual module is on: the addresses start with the language (``/fr/page/``).

    ``ROOT_URLCONF`` is the multilingual one here so that ``reverse()`` called by the test itself
    builds the same addresses as the middleware makes the requests use.
    """

    def setUp(self):
        super().setUp()
        make_settings(multilingual_enabled=True)
