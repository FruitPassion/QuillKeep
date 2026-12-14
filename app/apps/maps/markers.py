"""Which markers a reader may see."""

from pages import access
from pages.models import Page


def visible_markers(user, markers) -> list:
    """The ``markers`` that ``user`` may see: those without a page, and those of a page they may
    read. A marker names its place and links to it, so it would otherwise tell of a hidden page.

    Two queries at most, whatever the number of markers.
    """
    markers = list(markers)
    linked = {marker.page_id for marker in markers if marker.page_id}
    if not linked:
        return markers
    # Under an unpublished page the address answers 404 (see ``pages.services``).
    readable = set(
        Page.objects.reachable().filter(pk__in=linked).values_list("pk", flat=True)
    ) & access.visible_page_ids(user)
    return [m for m in markers if m.page_id is None or m.page_id in readable]
