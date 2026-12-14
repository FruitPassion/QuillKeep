"""The recent pages of the home page: the newest, and those whose text was last rewritten.

A page is new when it is first published (``Page.published_at``), and rewritten when its title or
its text changes for a reader (``Page.text_changed_at``, set by ``pages.history``). Folders (pages
without text) and the home page are left out.
"""

from django.db.models import F

from pages import access
from pages.models import Page

COUNT = 5


def _readable(queryset, visible: frozenset) -> list[int]:
    """The first ids of ``queryset`` among ``visible``: read one by one, until there are enough."""
    found = []
    for pk in queryset.values_list("pk", flat=True).iterator():
        if pk in visible:
            found.append(pk)
            if len(found) == COUNT:
                break
    return found


def recent_pages(user, home: Page) -> tuple[list[Page], list[Page]]:
    """``(new pages, rewritten pages)``, the latest first, those ``user`` may read. A new page is
    not listed twice."""
    visible = access.visible_page_ids(user)
    pages = Page.objects.reachable().filter(content_md__regex=r"\S").exclude(pk=home.pk)
    new = _readable(pages.order_by("-published_at", "-pk"), visible)
    # What was rewritten before a page was published, nobody has read.
    rewritten = pages.filter(text_changed_at__gt=F("published_at")).exclude(pk__in=new)
    updated = _readable(rewritten.order_by("-text_changed_at", "-pk"), visible)

    found = Page.objects.defer("content_md").in_bulk([*new, *updated])
    return [found[pk] for pk in new], [found[pk] for pk in updated]
