from uuid import uuid4

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class MarkdownImage(models.Model):
    file = models.ImageField(upload_to="markdown_images/", verbose_name=_("File"))
    uploaded_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Uploaded at"))
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="markdown_images",
        verbose_name=_("Uploaded by"),
    )

    class Meta:
        verbose_name = _("Markdown image")
        verbose_name_plural = _("Markdown images")
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"Image #{self.pk} ({self.file.name})"

    @property
    def url(self):
        return self.file.url.replace("/media/", "media/")

    @classmethod
    def filename(cls, extension="webp"):
        return uuid4().hex + timezone.now().strftime("_%Y%m%d_%H%M%S") + f".{extension}"


class MarkdownImageUsage(models.Model):
    image = models.ForeignKey(
        MarkdownImage,
        related_name="usages",
        on_delete=models.CASCADE,
        verbose_name=_("Image"),
    )

    content_type = models.ForeignKey(
        ContentType, on_delete=models.CASCADE, verbose_name=_("Content type")
    )
    object_id = models.PositiveBigIntegerField(verbose_name=_("Object ID"))
    content_object = GenericForeignKey("content_type", "object_id")
    field_name = models.CharField(
        max_length=64, default="content_md", verbose_name=_("Field name")
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))

    class Meta:
        verbose_name = _("Markdown image usage")
        verbose_name_plural = _("Markdown image usages")
        constraints = [
            models.UniqueConstraint(
                fields=["image", "content_type", "object_id", "field_name"],
                name="uniq_image_usage_per_field",
            )
        ]

    def __str__(self):
        return f"{self.image_id} used by {self.content_type.app_label}.{self.content_type.model}#{self.object_id}:{self.field_name}"
