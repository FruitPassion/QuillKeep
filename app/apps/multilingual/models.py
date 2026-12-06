from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils.translation import gettext_lazy as _


class Translation(models.Model):
    """The texts of one object in one language (``{"title": "...", "content_md": "..."}``).

    One row per object and language, for any model of the registry: translating another field
    or another model needs no migration. A text that is empty is not stored: the main language
    shows instead.
    """

    content_type = models.ForeignKey(
        ContentType, on_delete=models.CASCADE, verbose_name=_("Content type")
    )
    object_id = models.PositiveBigIntegerField(_("Object ID"))
    language = models.CharField(_("Language"), max_length=10)
    data = models.JSONField(_("Texts"), default=dict)
    updated_at = models.DateTimeField(_("Updated at"), auto_now=True)

    class Meta:
        verbose_name = _("Translation")
        verbose_name_plural = _("Translations")
        constraints = [
            models.UniqueConstraint(
                fields=["content_type", "language", "object_id"],
                name="uniq_translation",
            )
        ]

    def __str__(self):
        return f"{self.content_type_id}:{self.object_id} [{self.language}]"
