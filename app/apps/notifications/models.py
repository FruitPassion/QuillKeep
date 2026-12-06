from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils.translation import gettext_lazy as _


class Notification(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name=_("User"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))
    message = models.CharField(max_length=300, verbose_name=_("Message"))
    url = models.CharField(max_length=255, blank=True, verbose_name=_("URL"))
    is_read = models.BooleanField(default=False, verbose_name=_("Read"))

    class Meta:
        verbose_name = _("Notification")
        verbose_name_plural = _("Notifications")
        ordering = ["-created_at"]

    def __str__(self):
        return f"Notif -> {self.user}: {self.message}"


class ChangeLog(models.Model):
    ACTIONS = [
        ("create", _("Creation")),
        ("update", _("Modification")),
        ("delete", _("Suppression")),
    ]
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))
    actor = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, verbose_name=_("Actor")
    )
    object_type = models.CharField(
        max_length=30, verbose_name=_("Object type")
    )  # "Page" | "Map" | "MapMarker"
    object_id = models.IntegerField(verbose_name=_("Object ID"))
    object_repr = models.CharField(max_length=255, verbose_name=_("Object name"))
    action = models.CharField(max_length=10, choices=ACTIONS, verbose_name=_("Action"))
    url = models.CharField(max_length=255, blank=True, verbose_name=_("URL"))

    class Meta:
        verbose_name = _("Change log entry")
        verbose_name_plural = _("Change log")
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.actor or _('System')} {self.action} {self.object_type} {self.object_repr}"


@receiver([post_save, post_delete], sender=Notification)
def _forget_unread(sender, instance, **kwargs):
    from notifications.queries import forget_unread

    forget_unread([instance.user_id])
