from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET

from maps.models import Map
from multilingual.decorators import content_language_from_query
from setup.modules import MAPS, module_required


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


@require_GET
@module_required(MAPS)
@content_language_from_query
def map_markers_geojson(request, slug):
    m = get_object_or_404(Map, slug=slug, is_published=True)
    features = []
    for mk in m.markers.select_related("page").all():
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [mk.x, mk.y]},
                "properties": {
                    "title": mk.title,
                    "popupHtml": mk.popup_html,
                    "url": mk.page.get_absolute_url() if mk.page_id else (mk.url or ""),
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
