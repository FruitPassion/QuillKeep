from django.contrib.contenttypes.models import ContentType
from django.db.models.signals import post_delete
from django.dispatch import receiver

from campaigns.models import Campaign, Session
from core.models import MarkdownImage, MarkdownImageUsage
from pages.models import Page


@receiver(post_delete, sender=Page)
@receiver(post_delete, sender=Campaign)
@receiver(post_delete, sender=Session)
def any_post_delete(sender, instance, **kwargs):
    ct = ContentType.objects.get_for_model(sender)
    usage_qs = MarkdownImageUsage.objects.filter(content_type=ct, object_id=instance.pk)

    image_ids = list(usage_qs.values_list("image_id", flat=True))
    usage_qs.delete()

    for image_id in image_ids:
        if not MarkdownImageUsage.objects.filter(image_id=image_id).exists():
            img = MarkdownImage.objects.filter(id=image_id).first()
            if img:
                img.file.delete(save=False)
                img.delete()
