import logging

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save

from . import registry

logger = logging.getLogger(__name__)


def restore_main_texts(sender, instance, **kwargs):
    """An object shown in another language must never be saved with that language's texts.

    Nothing public saves content, so this does not happen; it keeps a mistake from overwriting
    the main language with a translation.
    """
    original = instance.__dict__.pop("_mt_original", None)
    if original:
        logger.warning(
            "%s %s was saved while translated: its main texts are restored.",
            instance._meta.label,
            instance.pk,
        )
        instance.__dict__.update(original)
        instance._mt_language = None


def forget_translations(sender, instance, **kwargs):
    from django.contrib.contenttypes.models import ContentType

    from .models import Translation

    Translation.objects.filter(
        content_type=ContentType.objects.get_for_model(sender), object_id=instance.pk
    ).delete()


def _reindex(page_id) -> None:
    """The search holds the title and the text of each language."""
    from pages import search
    from pages.models import Page

    from . import context

    with context.translating(None):  # the page as it is stored, not in a language
        page = Page.objects.filter(pk=page_id).first()
    if page is not None:
        search.index_page(page)


def settings_will_change(sender, instance, **kwargs):
    """The index has a row per language: it follows the module and the main language."""
    from setup.models import InstanceSettings

    stored = (
        InstanceSettings.objects.filter(pk=instance.pk)
        .values("multilingual_enabled", "default_language")
        .first()
    )
    if stored is None:
        return
    if stored != {
        "multilingual_enabled": instance.multilingual_enabled,
        "default_language": instance.default_language,
    }:
        from pages import search
        from setup.services import invalidate_instance_config

        # The configuration is read again first, then the index is built from it.
        invalidate_instance_config()
        transaction.on_commit(search.rebuild)


def keep_image_usages(sender, instance, **kwargs):
    from core.utils.signal_helper import sync_usages_for_translation

    sync_usages_for_translation(instance)


def forget_image_usages(sender, instance, **kwargs):
    from core.utils.signal_helper import forget_usages_of

    forget_usages_of(instance)


def translation_changed(sender, instance, **kwargs):
    """What is kept in memory or in the cache from the texts must be built again."""
    model = instance.content_type.model_class()
    label = model._meta.label_lower if model else ""
    if label in ("pages.page", "pages.navgroup"):
        # The navigation holds the titles: same version as the pages and their rights.
        from pages import access

        access.bump()
        transaction.on_commit(access.bump)
    if label == "pages.page":
        _reindex(instance.object_id)
    elif label == "setup.instancesettings":
        from setup.services import invalidate_instance_config

        invalidate_instance_config()


def connect():
    from setup.models import InstanceSettings

    from .models import Translation

    pre_save.connect(
        settings_will_change, sender=InstanceSettings, dispatch_uid="mt-settings"
    )
    post_save.connect(keep_image_usages, sender=Translation, dispatch_uid="mt-usages")
    post_delete.connect(
        forget_image_usages, sender=Translation, dispatch_uid="mt-usages-delete"
    )
    post_save.connect(
        translation_changed, sender=Translation, dispatch_uid="mt-changed"
    )
    post_delete.connect(
        translation_changed, sender=Translation, dispatch_uid="mt-changed-delete"
    )
    for model in registry.registered_models():
        pre_save.connect(
            restore_main_texts,
            sender=model,
            dispatch_uid=f"mt-restore-{model._meta.label_lower}",
        )
        post_delete.connect(
            forget_translations,
            sender=model,
            dispatch_uid=f"mt-forget-{model._meta.label_lower}",
        )
