"""Orphan pages: those nothing in the wiki refers to.

A reference is a [[link]] in the text of another page, a relation, and, while their module is on,
a session (link or entity), a map marker or a calendar entry. Links written in a GM note, in code
or only in a translation do not count, nor those of a page nobody can open.
"""

from campaigns.models import Session, SessionLink
from health.wanted import may_link
from maps.models import MapMarker
from pages.models import Page, PageLink, Relation
from pages.utils import links_in
from timeline.models import CalendarEntry


def _referenced(config, reachable: set) -> set:
    """The ids of the pages something refers to. ``reachable``: the pages that can be opened."""
    links = (
        PageLink.objects.exclude(to_page=None)
        .values_list("from_page_id", "to_page_id")
        .order_by()
        .distinct()
    )
    found = {
        target for source, target in links if source != target and source in reachable
    }

    # A relation is shown on both of its pages: each one leads to the other.
    for source, target in Relation.objects.values_list("source_id", "target_id"):
        if source == target:
            continue
        if source in reachable:
            found.add(target)
        if target in reachable:
            found.add(source)

    if config.campaigns_enabled:
        found.update(SessionLink.objects.values_list("to_page_id", flat=True))
        found.update(Session.entities.through.objects.values_list("page_id", flat=True))
    if config.maps_enabled:
        found.update(MapMarker.objects.values_list("page_id", flat=True))
    if config.calendar_enabled:
        found.update(CalendarEntry.objects.values_list("page_id", flat=True))
        # The links of the descriptions are not recorded: read now.
        for text in CalendarEntry.objects.filter(
            may_link("description_md")
        ).values_list("description_md", flat=True):
            found.update(pk for pk, *_rest in links_in(text))
    return found


def orphan_pages(config) -> list[Page]:
    """In the order of the tree. The home page and the folders (pages without text) are not
    listed. ``config``: the settings of the instance (modules that are on)."""
    reachable = set(Page.objects.reachable().values_list("pk", flat=True))
    referenced = _referenced(config, reachable)
    candidates = (
        Page.objects.reachable()
        .exclude(slug="home", parent=None)
        .filter(content_md__regex=r"\S")
        .defer("content_md")
        .order_by("tree_id", "lft")
    )
    return [page for page in candidates if page.pk not in referenced]
