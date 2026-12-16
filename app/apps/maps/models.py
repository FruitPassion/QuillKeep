from urllib.parse import urlsplit

from django.db import models
from django.template.defaultfilters import linebreaks_filter
from django.urls import reverse
from django.utils.html import format_html
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from maps import thumbnails
from multilingual.query import TranslatableManager


class Map(models.Model):
    title = models.CharField(max_length=200, verbose_name=_("Title"))
    slug = models.SlugField(max_length=100, unique=True, verbose_name=_("Slug"))
    image = models.ImageField(upload_to="maps/", verbose_name=_("Image"))
    width_px = models.PositiveIntegerField(
        help_text=_("Original image width (px)"), verbose_name=_("Width (px)")
    )
    height_px = models.PositiveIntegerField(
        help_text=_("Original image height (px)"), verbose_name=_("Height (px)")
    )
    thumbnail = models.ImageField(
        upload_to="maps/thumbs/",
        blank=True,
        editable=False,
        verbose_name=_("Thumbnail"),
    )
    is_published = models.BooleanField(default=True, verbose_name=_("Published"))

    min_zoom = models.IntegerField(default=-2, verbose_name=_("Minimum zoom"))
    max_zoom = models.IntegerField(default=2, verbose_name=_("Maximum zoom"))
    default_zoom = models.IntegerField(default=0, verbose_name=_("Default zoom"))

    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated at"))

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Map")
        verbose_name_plural = _("Maps")
        ordering = ["title"]

    def __str__(self):
        return self.title

    # The image the thumbnail was made from, when the map was read from the database.
    _thumbnailed_image = None

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        if "image" in field_names:
            instance._thumbnailed_image = values[field_names.index("image")]
        return instance

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)
        stored = self.image.name
        changed = self._thumbnailed_image not in (None, stored)
        if stored and (changed or not self.thumbnail):
            thumbnails.refresh(self)
        self._thumbnailed_image = stored

    def get_absolute_url(self):
        return reverse("map-detail", args=[self.slug])

    @property
    def close_zoom(self) -> int:
        """The zoom to show one place of the map: a step closer than the whole."""
        return min(self.max_zoom, self.default_zoom + 1)

    @property
    def bounds(self):
        return [[0, 0], [self.height_px, self.width_px]]


class MapMarkerIcon(models.Model):
    name = models.CharField(
        max_length=50,
        unique=True,
        help_text=_("Internal name (e.g., 'castle', 'tree')"),
        verbose_name=_("Name"),
    )
    icon = models.ImageField(
        upload_to="map_icons/",
        help_text=_("Icon image (e.g., 32x32px)"),
        verbose_name=_("Icon"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Marker icon")
        verbose_name_plural = _("Marker icons")
        ordering = ["name"]

    def __str__(self):
        return self.name


class MapMarker(models.Model):
    map = models.ForeignKey(
        Map, related_name="markers", on_delete=models.CASCADE, verbose_name=_("Map")
    )
    x = models.FloatField(
        help_text=_("Position X (px) from the left"), verbose_name=_("X (px)")
    )
    y = models.FloatField(
        help_text=_("Position Y (px) from the bottom"), verbose_name=_("Y (px)")
    )
    title = models.CharField(max_length=200, verbose_name=_("Title"))
    page = models.ForeignKey(
        "pages.Page",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Page"),
    )
    url = models.URLField(
        blank=True, help_text=_("Custom URL if no linked page"), verbose_name=_("URL")
    )
    description = models.TextField(
        blank=True, default="", verbose_name=_("Description")
    )
    icon = models.ForeignKey(
        MapMarkerIcon,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Icon"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Map marker")
        verbose_name_plural = _("Map markers")
        ordering = ["title"]

    def __str__(self):
        return f"{self.title} @ {self.x:.0f},{self.y:.0f}"

    @property
    def popup_html(self):
        """The HTML of the marker's popup, which Leaflet inserts as it is.

        The title and the address are escaped, and only an http(s) address becomes a link: a
        marker is edited by staff, but what it holds is shown to every visitor.
        """
        body = linebreaks_filter(self.description)
        link = ""
        if self.page_id:
            link = format_html(
                '<p><a class="map-popup__link" href="{}">'
                '<i class="fa-solid fa-arrow-right" aria-hidden="true"></i> {}</a></p>',
                self.page.get_absolute_url(),
                _("Open page"),
            )
        elif self.url and urlsplit(self.url).scheme in ("http", "https"):
            link = format_html(
                '<p><a class="map-popup__link" href="{}" target="_blank" rel="noopener">'
                '<i class="fa-solid fa-arrow-up-right-from-square" aria-hidden="true"></i> {}</a></p>',
                self.url,
                _("Open link"),
            )
        return format_html(
            '<h3 class="map-popup__title">{}</h3>{}{}', self.title, body, link
        )
