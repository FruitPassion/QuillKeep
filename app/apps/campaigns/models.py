from django.conf import settings
from django.contrib.auth.models import Group, User
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.visibility import (
    VIS_GROUPS,
    VIS_PRIVATE,
    VIS_PUBLIC,
    VIS_USERS,
    VISIBILITY_CHOICES,
)
from multilingual.query import TranslatableManager


class Campaign(models.Model):
    title = models.CharField(max_length=200, verbose_name=_("Title"))
    slug = models.SlugField(max_length=120, unique=True, verbose_name=_("Slug"))
    description = models.TextField(
        blank=True, default="", verbose_name=_("Description")
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Created by"),
    )

    visibility = models.CharField(
        max_length=10,
        choices=VISIBILITY_CHOICES,
        default=VIS_PUBLIC,
        verbose_name=_("Visibility"),
    )
    allowed_groups = models.ManyToManyField(
        Group,
        blank=True,
        related_name="campaigns_allowed",
        verbose_name=_("Allowed groups"),
    )
    allowed_users = models.ManyToManyField(
        User,
        blank=True,
        related_name="campaigns_allowed",
        verbose_name=_("Allowed users"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Campaign")
        verbose_name_plural = _("Campaigns")
        ordering = ["title"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            from django.utils.text import slugify

            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse("campaign-detail", args=[self.slug])

    def has_access(self, user) -> bool:
        if self.visibility == VIS_PUBLIC:
            return True
        if not user.is_authenticated:
            return False
        if user.is_superuser or user.is_staff:
            return True
        if self.visibility == VIS_PRIVATE:
            return False
        if self.visibility == VIS_USERS:
            return self.allowed_users.filter(pk=user.pk).exists()
        if self.visibility == VIS_GROUPS:
            return self.allowed_groups.filter(user=user).exists()
        return False


class Session(models.Model):
    campaign = models.ForeignKey(
        Campaign,
        related_name="sessions",
        on_delete=models.CASCADE,
        verbose_name=_("Campaign"),
    )
    number = models.PositiveIntegerField(
        null=True, blank=True, help_text=_("Session number"), verbose_name=_("Number")
    )
    title = models.CharField(
        max_length=200,
        help_text=_("Ex: Meeting with the king"),
        verbose_name=_("Title"),
    )
    date = models.DateField(null=True, blank=True, verbose_name=_("Date"))
    content_md = models.TextField(
        blank=True, default="", verbose_name=_("Content (Markdown)")
    )
    entities = models.ManyToManyField(
        "pages.Page",
        blank=True,
        related_name="sessions",
        verbose_name=_("Entities"),
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Created by"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Session")
        verbose_name_plural = _("Sessions")
        ordering = ["-date", "-id"]

    def __str__(self):
        n = f"Session {self.number} - " if self.number is not None else ""
        return f"{n}{self.title}"

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse("session-detail", args=[self.campaign.slug, self.id])

    def has_access(self, user) -> bool:
        return self.campaign.has_access(user)


class SessionLink(models.Model):
    """A link to a page written in the text of a session (as ``pages.PageLink`` for the pages)."""

    session = models.ForeignKey(
        Session,
        related_name="links",
        on_delete=models.CASCADE,
        verbose_name=_("Session"),
    )
    to_page = models.ForeignKey(
        "pages.Page",
        null=True,
        blank=True,
        related_name="session_links",
        on_delete=models.SET_NULL,
        verbose_name=_("To page"),
    )
    target_slug = models.SlugField(
        max_length=200, blank=True, verbose_name=_("Target slug")
    )
    target_title = models.CharField(
        max_length=200, blank=True, default="", verbose_name=_("Name written")
    )

    class Meta:
        verbose_name = _("Session link")
        verbose_name_plural = _("Session links")
        indexes = [models.Index(fields=["to_page"])]

    def __str__(self):
        return f"{self.session_id} -> {self.to_page_id or self.target_slug}"
