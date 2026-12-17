from django.core.cache import cache
from django.http import Http404
from django.utils.translation import gettext_lazy as _

from core import versions
from pages import access
from pages.models import Page, PageLink

_TTL = 3600
_local = (None, None)  # (key, index) of this worker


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
    visible = access.visible_page_ids(user)
    found = [pk for pk in _linked_from().get(page.pk, ()) if pk in visible]
    if not found:  # most pages: no query
        return []
    return sorted(
        Page.objects.filter(pk__in=found).defer("content_md"),
        key=lambda other: other.title.casefold(),
    )


def _linked_from() -> dict[int, tuple[int, ...]]:
    """For each page, the pages whose text links to it. Read for the whole wiki at once (two
    queries) and kept, in the shared cache and in each worker, under the versions of the pages
    (``pages.access``) and of the links (``core.versions.graph``)."""
    global _local
    key = f"backlinks:{access.version()}:{versions.graph.get()}"
    if _local[0] == key:
        return _local[1]
    found = cache.get(key)
    if found is None:
        found = _build_linked_from()
        cache.set(key, found, _TTL)
    _local = (key, found)
    return found


def _build_linked_from() -> dict[int, tuple[int, ...]]:
    # Under an unpublished page the address answers 404: such a page is nobody's backlink.
    # Parents come before their children.
    reachable = set()
    rows = Page.objects.order_by("tree_id", "lft").values_list(
        "pk", "parent_id", "is_published"
    )
    for pk, parent_id, published in rows:
        if published and (parent_id is None or parent_id in reachable):
            reachable.add(pk)
    found: dict = {}
    links = (
        PageLink.objects.exclude(to_page=None)
        .values_list("from_page_id", "to_page_id")
        .order_by()
        .distinct()
    )
    for source, target in links:
        if source != target and source in reachable:
            found.setdefault(target, []).append(source)
    return {target: tuple(sources) for target, sources in found.items()}
