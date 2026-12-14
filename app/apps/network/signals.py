"""What starts a new version of the graph. The pages themselves are covered by the version of
``pages.access``, and the links by ``pages.utils.rebuild_page_links_for``."""

from django.db.models.signals import m2m_changed, post_delete, post_save

from core import versions
from pages.models import Page, Relation, Tag
from timeline.models import Calendar, CalendarEntry, CalendarInstant, CalendarSpan

for _model in (Relation, Calendar, CalendarEntry, CalendarInstant, CalendarSpan):
    post_save.connect(
        versions.graph.bump, sender=_model, dispatch_uid=f"graph-{_model.__name__}"
    )
    post_delete.connect(
        versions.graph.bump, sender=_model, dispatch_uid=f"graph-del-{_model.__name__}"
    )

# A deleted tag leaves its pages without saying so through m2m_changed.
post_delete.connect(versions.graph.bump, sender=Tag, dispatch_uid="graph-del-tag")


def _tags_changed(sender, action, **kwargs):
    if action in ("post_add", "post_remove", "post_clear"):
        versions.graph.bump()


m2m_changed.connect(_tags_changed, sender=Page.tags.through, dispatch_uid="graph-tags")
