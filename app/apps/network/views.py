from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from network import graph
from setup.modules import CALENDAR, NETWORK, is_enabled, module_required
from timeline.models import Era


@require_GET
@module_required(NETWORK)
def graph_page(request):
    eras = []
    if is_enabled(CALENDAR, request):
        eras = Era.objects.select_related("start", "end").order_by(
            "order", "start_ordinal"
        )
    return render(
        request,
        "network/graph.html",
        {
            "kinds": graph.FAMILIES,
            "eras": eras,
            "show_period": is_enabled(CALENDAR, request),
        },
    )


@require_GET
@module_required(NETWORK)
def graph_data(request):
    around = request.GET.get("around")
    if around is not None:
        if not around.isdigit():
            raise Http404
        around = int(around)
    depth = 2 if request.GET.get("depth") == "2" else 1
    data = graph.payload(request, around, depth)
    if data is None:
        raise Http404
    return JsonResponse(data)
