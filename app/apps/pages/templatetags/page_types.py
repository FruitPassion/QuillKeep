from django import template
from django.utils.html import format_html

from setup.page_types import PAGE_TYPES

register = template.Library()


@register.simple_tag
def type_class(page_type):
    """``type-person``: lets the stylesheet colour what belongs to a type of page."""
    return f"type-{page_type}" if page_type in PAGE_TYPES else ""


@register.simple_tag
def type_icon(page_type):
    """The icon of a type of page, shown (and coloured) only when the instance uses type colours."""
    known = PAGE_TYPES.get(page_type)
    if not known:
        return ""
    return format_html('<i class="{} type-icon" aria-hidden="true"></i>', known.icon)
