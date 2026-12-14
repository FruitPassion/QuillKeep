from django.db.models import Exists, OuterRef
from django.http import Http404
from django.utils.translation import gettext_lazy as _

from pages.models import Page


def resolve_page_by_path_for_user(path: str, user) -> Page:
    segments = [s for s in (path or "").strip("/").split("/") if s] or ["home"]
    # One query for the whole path: every published page with one of these slugs, then walk down.
    found = {
        (page.parent_id, page.slug): page
        for page in Page.objects.filter(slug__in=segments, is_published=True)
    }
    page = None
    parent_id = None
    for slug in segments:
        page = found.get((parent_id, slug))
        if page is None:
            raise Http404(_("Page not found"))
        parent_id = page.pk
    # Readable only if its ancestors are too (that is part of the rule): 404 rather than 403, so
    # as not to disclose that it exists.
    if not page.has_access(user):
        raise Http404(_("Page not found"))
    return page


def pages_mentioning(page: Page, user) -> list[Page]:
    """The published pages whose text links to ``page``, by title, those ``user`` may read."""
    # Under an unpublished page the address answers 404: its title must not show either.
    unpublished_above = Page.objects.filter(
        tree_id=OuterRef("tree_id"),
        lft__lt=OuterRef("lft"),
        rght__gt=OuterRef("rght"),
        is_published=False,
    )
    found = (
        Page.objects.filter(outgoing_links__to_page=page, is_published=True)
        .exclude(Exists(unpublished_above))
        .exclude(pk=page.pk)
        .defer("content_md")
        .distinct()
    )
    return sorted(
        (other for other in found if other.has_access(user)),
        key=lambda other: other.title.casefold(),
    )
