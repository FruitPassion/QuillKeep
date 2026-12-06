from django import template

from notifications.queries import unread_count

register = template.Library()


@register.simple_tag(name="unread_notifs_count", takes_context=True)
def unread_notifs_count(context):
    request = context.get("request")
    user = request.user
    if not user or not user.is_authenticated:
        return 0
    return unread_count(user, request)
