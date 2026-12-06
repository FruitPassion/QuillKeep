from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SetupConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "setup"
    verbose_name = _("Instance")

    def ready(self):
        from . import logs, sqlite  # noqa: F401  (sqlite connects its signal)

        logs.install()
        self._watch_the_configuration()

    @staticmethod
    def _watch_the_configuration():
        from django.db.models.signals import post_delete, post_save
        from django.test.signals import setting_changed

        from .models import CustomFont, InstanceSettings
        from .services import invalidate_instance_config, settings_changed

        for model in (InstanceSettings, CustomFont):
            for signal in (post_save, post_delete):
                signal.connect(
                    invalidate_instance_config,
                    sender=model,
                    dispatch_uid=f"instance-config-{signal.__class__.__name__}-{model.__name__}",
                )
        # Tests (and only they) change Django settings (INSTANCE_OVERRIDES, LANGUAGES...) at runtime.
        setting_changed.connect(
            settings_changed, dispatch_uid="instance-config-settings"
        )
