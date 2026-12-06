from django.db.models.signals import post_save
from django.dispatch import receiver

from campaigns.models import Session
from core.utils.signal_helper import sync_usages_for_instance


@receiver(post_save, sender=Session)
def session_post_save(sender, instance, **kwargs):
    sync_usages_for_instance(instance)
