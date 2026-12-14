from django.db import models
from django.utils.translation import gettext_lazy as _

from pages.models import Page


class IgnoredTitle(models.Model):
    """A page whose title is too common a word: its mentions are not reported."""

    page = models.OneToOneField(
        Page, on_delete=models.CASCADE, related_name="+", verbose_name=_("Page")
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))

    class Meta:
        verbose_name = _("Ignored title")
        verbose_name_plural = _("Ignored titles")
        ordering = ["page__title"]

    def __str__(self):
        return self.page.title
