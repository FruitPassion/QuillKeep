import zlib

from django.core.cache import cache

from notifications.models import Notification
from setup.modules import hidden_url_pattern


def notifications_of(user, request=None):
    """The notifications of ``user``, without those that lead to a module that is turned off."""
    queryset = Notification.objects.filter(user=user)
    if pattern := hidden_url_pattern(request):
        queryset = queryset.exclude(url__regex=pattern)
    return queryset


UNREAD_TTL = 300


def unread_count(user, request=None) -> int:
    """How many unread notifications ``user`` has: shown on every page, so kept for a few minutes.

    Kept per module setting (the notifications of a module that is off do not count), and
    forgotten as soon as a notification is added, read or removed (``forget_unread``).
    """
    pattern = hidden_url_pattern(request) or ""
    setting = zlib.crc32(pattern.encode())
    key = f"unread:{user.pk}"
    counts = cache.get(key) or {}
    if setting not in counts:
        counts[setting] = notifications_of(user, request).filter(is_read=False).count()
        cache.set(key, counts, UNREAD_TTL)
    return counts[setting]


def forget_unread(user_ids) -> None:
    cache.delete_many([f"unread:{pk}" for pk in user_ids])
