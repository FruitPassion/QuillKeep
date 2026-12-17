from django.contrib.auth.models import Group, User
from django.db import transaction
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_save
from django.dispatch import receiver

from core import versions
from core.utils.signal_helper import (
    forget_usages_of,
    sync_usages_for_instance,
    sync_usages_for_revision,
)
from maps.models import Map
from pages import access, search
from pages.models import NavGroup, Page, PageRevision, PageSlugAlias, PageTemplate
from pages.utils import rebuild_links_about, rebuild_page_links_for


@receiver(pre_save, sender=Page)
def create_slug_alias_on_change(sender, instance: Page, **kwargs):
    """If the slug changes, keep the old one as an alias."""
    if not instance.pk:
        return

    try:
        old = Page.objects.get(pk=instance.pk)
    except Page.DoesNotExist:
        return

    if old.slug != instance.slug:
        PageSlugAlias.objects.get_or_create(page=instance, slug=old.slug)
    # Where the page is (its URL, and who points to it) is part of the rendered texts, and so is
    # its title: [[links]] are found by it.
    instance._moved = (
        old.slug != instance.slug
        or old.parent_id != instance.parent_id
        or old.title != instance.title
    )


# ---------------------------------------------------------------------------
# What decides who sees what (see pages.access): any change starts a new version of it.
# Connected first: the receivers below look pages up in what is rebuilt under the new version.
# Once now, for this request, and once more when the transaction is committed: another worker
# that read the old data in between must not keep its answer under the new version.
# ---------------------------------------------------------------------------


def _access_changed(**kwargs):
    access.bump()
    transaction.on_commit(access.bump)


for _model in (Page, PageSlugAlias, NavGroup, Group):
    post_save.connect(_access_changed, sender=_model, dispatch_uid=f"access-{_model}")
    post_delete.connect(
        _access_changed, sender=_model, dispatch_uid=f"access-del-{_model}"
    )


@receiver(m2m_changed)
def access_lists_changed(sender, action, **kwargs):
    if (
        action in ("post_add", "post_remove", "post_clear")
        and sender in _ACCESS_THROUGH
    ):
        _access_changed()


_ACCESS_THROUGH = {
    Page.allowed_groups.through,
    Page.allowed_users.through,
    Page.edit_groups.through,
    Page.edit_users.through,
    NavGroup.allowed_groups.through,
    NavGroup.allowed_users.through,
    User.groups.through,
}


@receiver(post_save, sender=Page)
def update_links_on_save(sender, instance: Page, created, **kwargs):
    rebuild_page_links_for(instance)
    if created or getattr(instance, "_moved", False):
        rebuild_links_about(instance)


@receiver(post_save, sender=Page)
def page_post_save(sender, instance, **kwargs):
    sync_usages_for_instance(instance)


@receiver(post_save, sender=PageTemplate)
def template_post_save(sender, instance, **kwargs):
    sync_usages_for_instance(instance)


@receiver(post_delete, sender=PageTemplate)
def template_post_delete(sender, instance, **kwargs):
    forget_usages_of(instance)


@receiver(post_save, sender=PageRevision)
def revision_post_save(sender, instance, **kwargs):
    sync_usages_for_revision(instance)


@receiver(post_delete, sender=PageRevision)
def revision_post_delete(sender, instance, **kwargs):
    forget_usages_of(instance)


@receiver(post_save, sender=Page)
def update_search_index(sender, instance, **kwargs):
    search.index_page(instance)


@receiver(post_delete, sender=Page)
def remove_from_search_index(sender, instance, **kwargs):
    search.remove_page(instance.pk)


# What the rendered Markdown depends on (see core.versions): which pages and maps exist, and
# at which address. Editing the text of a page does not change that.
@receiver(post_save, sender=Page)
def links_may_have_changed(sender, instance, created, **kwargs):
    if created or getattr(instance, "_moved", False):
        versions.links.bump()


post_delete.connect(versions.links.bump, sender=Page, dispatch_uid="links-page-deleted")
post_save.connect(
    versions.links.bump, sender=PageSlugAlias, dispatch_uid="links-alias-saved"
)
post_delete.connect(
    versions.links.bump, sender=PageSlugAlias, dispatch_uid="links-alias-deleted"
)
post_save.connect(versions.links.bump, sender=Map, dispatch_uid="links-map-saved")
post_delete.connect(versions.links.bump, sender=Map, dispatch_uid="links-map-deleted")
