import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class AllowedDiscordUser(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("User"),
    )
    discord_id = models.CharField(
        max_length=64, unique=True, verbose_name=_("Discord ID")
    )
    note = models.CharField(max_length=255, blank=True, verbose_name=_("Note"))

    class Meta:
        verbose_name = _("Allowed Discord user")
        verbose_name_plural = _("Allowed Discord users")

    def __str__(self):
        return self.discord_id + (f" ({self.user})" if self.user else "")


INVITATION_LIFETIME = timedelta(days=7)


def new_invitation_token() -> str:
    return secrets.token_urlsafe(24)


def default_invitation_expiry():
    return timezone.now() + INVITATION_LIFETIME


class InvitationQuerySet(models.QuerySet):
    def valid(self):
        return self.filter(used_at__isnull=True, expires_at__gt=timezone.now())


class Invitation(models.Model):
    """A link that lets one person create an account while the registration is "invite only"."""

    token = models.CharField(
        _("Token"),
        max_length=64,
        unique=True,
        default=new_invitation_token,
        editable=False,
    )
    note = models.CharField(
        _("Note"),
        max_length=255,
        blank=True,
        help_text=_("Who this invitation is for (only you see it)."),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("Created by"),
    )
    created_at = models.DateTimeField(_("Created at"), auto_now_add=True)
    expires_at = models.DateTimeField(
        _("Expires at"),
        default=default_invitation_expiry,
        help_text=_("The link stops working after this date."),
    )
    used_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("Used by"),
    )
    used_at = models.DateTimeField(_("Used at"), null=True, blank=True)

    objects = InvitationQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Invitation")
        verbose_name_plural = _("Invitations")

    def __str__(self):
        return self.note or self.token[:8]

    @property
    def is_valid(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()

    @classmethod
    def claim(cls, token: str) -> bool:
        """Marks a valid invitation as used. True for exactly one of several concurrent callers."""
        return bool(
            cls.objects.valid().filter(token=token).update(used_at=timezone.now())
        )


class Role(models.TextChoices):
    PLAYER = "player", _("Player")
    GM = "gm", _("Game master")


class Profile(models.Model):
    """What an account is in the game. No row means a player."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name=_("User"),
    )
    role = models.CharField(
        _("Role"),
        max_length=10,
        choices=Role.choices,
        default=Role.PLAYER,
        help_text=_("Game masters see the GM notes of the pages."),
    )

    class Meta:
        verbose_name = _("Profile")
        verbose_name_plural = _("Profiles")

    def __str__(self):
        return f"{self.user} ({self.get_role_display()})"
