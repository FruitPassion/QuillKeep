from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from maps.markers import visible_markers
from maps.models import Map
from multilingual.decorators import content_language_from_query
from setup.modules import MAPS, module_required
from setup.page_types import PAGE_TYPES


@require_GET
@module_required(MAPS)
@content_language_from_query
def map_config(request, slug):
    m = get_object_or_404(Map, slug=slug, is_published=True)
    data = {
        "slug": m.slug,
        "title": m.title,
        "image_url": m.image.url,
        "width_px": m.width_px,
        "height_px": m.height_px,
        "bounds": m.bounds,
        "min_zoom": m.min_zoom,
        "max_zoom": m.max_zoom,
        "default_zoom": m.default_zoom,
    }
    return JsonResponse(data)


# The icon of the places is a pin: inside the pin of the map it would only repeat it.
_PIN_SHAPED = "fa-solid fa-location-dot"


def _pin_icon(page) -> str:
    """The icon of a page, else that of its type (Font Awesome or RPG-Awesome classes), and
    nothing when that is a pin."""
    known = PAGE_TYPES.get(page.type)
    icon = page.icon or (known.icon if known else "")
    return "" if icon == _PIN_SHAPED else icon


@require_GET
@module_required(MAPS)
@content_language_from_query
def map_markers_geojson(request, slug):
    """The markers of a map. A marker with a page also tells the type and the icon of that page,
    which the default pin shows: only for pages the visitor may see (``visible_markers``)."""
    m = get_object_or_404(Map, slug=slug, is_published=True)
    features = []
    for mk in visible_markers(request.user, m.markers.select_related("page", "icon")):
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [mk.x, mk.y]},
                "properties": {
                    "id": mk.pk,
                    "title": mk.title,
                    "popupHtml": mk.popup_html,
                    "url": mk.page.get_absolute_url() if mk.page_id else (mk.url or ""),
                    "pageType": mk.page.type if mk.page_id else "",
                    "pageIcon": _pin_icon(mk.page) if mk.page_id else "",
                    "icon": (
                        {
                            "name": mk.icon.name,
                            "image": mk.icon.icon.url,
                        }
                        if mk.icon
                        else None
                    ),
                },
            }
        )
    return JsonResponse({"type": "FeatureCollection", "features": features})


@require_GET
@module_required(MAPS)
def map_list(request):
    maps = sorted(
        Map.objects.filter(is_published=True), key=lambda m: m.title.casefold()
    )
    return render(request, "maps/map_list.html", {"maps": maps})


@require_GET
@module_required(MAPS)
def map_detail(request, slug):
    m = get_object_or_404(Map, slug=slug, is_published=True)
    return render(
        request,
        "maps/map_detail.html",
        {"map": m, "marker": _asked_marker(request, m)},
    )


def _asked_marker(request, m):
    """The marker named by ``?marker=``, to centre on: None unless the reader may see it."""
    asked = request.GET.get("marker", "")
    # Longer than any key, and the database would refuse the number.
    if not (asked.isascii() and asked.isdigit() and len(asked) <= 18):
        return None
    found = visible_markers(request.user, m.markers.filter(pk=int(asked)))
    return found[0] if found else None
