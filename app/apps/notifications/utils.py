from django.conf import settings

from notifications.models import ChangeLog, Notification
from notifications.queries import forget_unread
from pages.models import Page


def language_neutral(url: str) -> str:
    """``/fr/some/page/`` -> ``/some/page/``: a stored link opens in the language of whoever
    follows it, not of whoever made the change."""
    codes = {code for code, _name in settings.LANGUAGES}
    head, _, rest = url.lstrip("/").partition("/")
    return f"/{rest}" if head in codes and url.startswith("/") else url


def log_change(actor, instance, action: str, message: str, url: str = ""):
    obj_type = type(instance).__name__
    url = language_neutral(
        url or (getattr(instance, "get_absolute_url", lambda: "")() or "")
    )
    entry = ChangeLog.objects.create(
        actor=actor,
        object_type=obj_type,
        object_id=instance.pk or 0,
        object_repr=str(instance),
        action=action,
        url=url,
    )
    notify_watchers(instance, message, url)
    return entry


def notify_watchers(instance, message: str, url: str = ""):
    """Tell the staff, and the editors of a page, that something changed (one row each)."""
    from django.contrib.auth import get_user_model

    user_model = get_user_model()
    recipients = set(
        user_model.objects.filter(is_staff=True, is_active=True).values_list(
            "pk", flat=True
        )
    )
    if isinstance(instance, Page):
        # declared editors, and the members of the groups declared as editors
        recipients.update(instance.edit_users.values_list("pk", flat=True))
        recipients.update(
            user_model.objects.filter(
                groups__in=instance.edit_groups.all()
            ).values_list("pk", flat=True)
        )
    Notification.objects.bulk_create(
        [Notification(user_id=pk, message=message, url=url) for pk in recipients]
    )
    forget_unread(recipients)
