from django.db.models.signals import post_save
from django.dispatch import receiver

from core.utils.signal_helper import sync_usages_for_instance
from timeline.models import CalendarEntry


@receiver(post_save, sender=CalendarEntry)
def calendar_entry_post_save(sender, instance, **kwargs):
    sync_usages_for_instance(instance)
