from django import template

from pages import nav

register = template.Library()


@register.simple_tag(takes_context=True)
def sidebar_nav(context, current_page=None):
    """The navigation sidebar (see ``pages.nav``)."""
    return nav.sidebar_html(context["request"].user, current_page)
