from django.db.models.signals import post_save
from django.dispatch import receiver

from campaigns.links import rebuild_session_links, rebuild_session_links_about
from campaigns.models import Session
from core.utils.signal_helper import sync_usages_for_instance
from pages.models import Page


@receiver(post_save, sender=Session)
def session_post_save(sender, instance, **kwargs):
    sync_usages_for_instance(instance)
    rebuild_session_links(instance)


# Connected after the receivers of ``pages``, which start a new version of the structure of the
# wiki (where names are looked up) and say whether the page has moved.
@receiver(post_save, sender=Page)
def links_of_the_sessions_may_lead_elsewhere(sender, instance, created, **kwargs):
    if created or getattr(instance, "_moved", False):
        rebuild_session_links_about(instance)
