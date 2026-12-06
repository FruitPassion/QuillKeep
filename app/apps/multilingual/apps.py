from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class MultilingualConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "multilingual"
    verbose_name = _("Multilingual")

    def ready(self):
        from . import signals

        signals.connect()
