from django import template

from core.utils.markdown import plain_text as _plain_text
from core.utils.markdown import render_markdown

register = template.Library()


@register.filter(name="markdownify")
def markdownify(value, request=None):
    """``{{ text|markdownify:request }}``. Without the request, GM notes are left out."""
    from accounts.roles import can_see_gm_notes

    user = getattr(request, "user", None)
    return render_markdown(value or "", gm_notes=can_see_gm_notes(user))


@register.filter(name="plain_text")
def plain_text(value):
    """The text without markup nor GM notes: what the search index may keep."""
    return _plain_text(value or "")
