from django import template
from django.urls import reverse

from network import graph
from setup.modules import NETWORK, is_enabled

register = template.Library()


@register.inclusion_tag("network/_local.html", takes_context=True)
def local_graph(context, page):
    """The "Connections" section of a page: nothing for a page that connects to nothing."""
    request = context.get("request")
    count = 0
    if request and is_enabled(NETWORK, request):
        count = graph.neighbour_count(request, page)
    if not count:
        return {"data_url": None}
    return {
        "data_url": f"{reverse('graph-data')}?around={page.pk}",
        "count": count,
        "LANGUAGE_CODE": context.get("LANGUAGE_CODE"),
    }
