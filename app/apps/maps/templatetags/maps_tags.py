from django import template

from maps.models import MapMarker
from setup.modules import MAPS, is_enabled

register = template.Library()


@register.inclusion_tag("maps/_on_the_map.html", takes_context=True)
def map_of(context, page):
    """The "On the map" section of a page that markers point to: one small map, on the first of
    them, and links to the other maps. The reader is on the page, so may see its markers.
    """
    request = context.get("request")
    if not (request and is_enabled(MAPS, request)):
        return {"marker": None}
    markers = (
        MapMarker.objects.filter(page=page, map__is_published=True)
        .select_related("map")
        .order_by("map__title", "map_id", "title", "pk")
    )
    first_of_each = {}
    for marker in markers:
        first_of_each.setdefault(marker.map_id, marker)
    marker, *others = first_of_each.values() or [None]
    return {"marker": marker, "others": others}
