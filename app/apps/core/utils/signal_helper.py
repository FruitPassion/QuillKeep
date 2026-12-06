from django.contrib.contenttypes.models import ContentType

from core.models import MarkdownImage, MarkdownImageUsage
from core.utils.markdown_images import extract_storage_names

MARKDOWN_FIELDS = {
    "Page": ["content_md"],
    "Session": ["content_md"],
    "CalendarEntry": ["description_md"],
}


def sync_usages_for_instance(instance):
    model_name = instance.__class__.__name__
    fields = MARKDOWN_FIELDS.get(model_name, [])
    if not fields:
        return

    ct = ContentType.objects.get_for_model(instance.__class__)
    for field_name in fields:
        sync_field_usages(instance, ct, field_name, getattr(instance, field_name, ""))


def sync_field_usages(instance, ct, field_name, md):
    """Makes the usages of ``instance.field_name`` (``md`` is its text) match its images."""
    names_in_md = extract_storage_names(md or "")

    images = MarkdownImage.objects.filter(file__in=names_in_md).only("id", "file")

    wanted_image_ids = set(images.values_list("id", flat=True))

    existing_qs = MarkdownImageUsage.objects.filter(
        content_type=ct, object_id=instance.pk, field_name=field_name
    )
    existing_image_ids = set(existing_qs.values_list("image_id", flat=True))

    to_add = wanted_image_ids - existing_image_ids
    to_remove = existing_image_ids - wanted_image_ids

    if to_add:
        MarkdownImageUsage.objects.bulk_create(
            [
                MarkdownImageUsage(
                    image_id=image_id,
                    content_type=ct,
                    object_id=instance.pk,
                    field_name=field_name,
                )
                for image_id in to_add
            ],
            ignore_conflicts=True,
        )

    if to_remove:
        remove_image_usages(instance, ct, field_name, to_remove)


def sync_usages_for_translation(translation):
    """The Markdown texts of a translation (``data``: ``{"content_md": "..."}``) use images too:
    without this, an image shown only in a translation would be reported unused."""
    ct = ContentType.objects.get_for_model(type(translation))
    texts = {
        name: text for name, text in translation.data.items() if name.endswith("_md")
    }
    for field_name, md in texts.items():
        sync_field_usages(translation, ct, field_name, md)
    gone = (
        set(
            MarkdownImageUsage.objects.filter(
                content_type=ct, object_id=translation.pk
            ).values_list("field_name", flat=True)
        )
        - texts.keys()
    )
    for field_name in gone:
        sync_field_usages(translation, ct, field_name, "")


def forget_usages_of(instance):
    """The object is gone: so are its usages, and the images nobody uses any more."""
    ct = ContentType.objects.get_for_model(type(instance))
    usages = MarkdownImageUsage.objects.filter(content_type=ct, object_id=instance.pk)
    image_ids = list(usages.values_list("image_id", flat=True))
    usages.delete()
    for image_id in image_ids:
        if not MarkdownImageUsage.objects.filter(image_id=image_id).exists():
            image = MarkdownImage.objects.filter(id=image_id).first()
            if image:
                image.file.delete(save=False)
                image.delete()


def remove_image_usages(instance, ct, field_name, to_remove):
    MarkdownImageUsage.objects.filter(
        content_type=ct,
        object_id=instance.pk,
        field_name=field_name,
        image_id__in=to_remove,
    ).delete()

    for image_id in to_remove:
        if not MarkdownImageUsage.objects.filter(image_id=image_id).exists():
            img = MarkdownImage.objects.filter(id=image_id).first()
            if img:
                img.file.delete(save=False)
                img.delete()
