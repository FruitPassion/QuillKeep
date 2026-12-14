from django import template
from django.urls import reverse

from network import graph
from setup.modules import NETWORK, is_enabled

register = template.Library()


@register.inclusion_tag("network/_local.html", takes_context=True)
def local_graph(context, page):
    """The "Connections" section of a page: nothing for a page that connects to nothing."""
    request = context.get("request")
    if not (
        request and is_enabled(NETWORK, request) and graph.has_neighbours(request, page)
    ):
        return {"data_url": None}
    return {
        "data_url": f"{reverse('graph-data')}?around={page.pk}",
        "LANGUAGE_CODE": context.get("LANGUAGE_CODE"),
    }
