from django import forms
from django.contrib import admin
from django.db import models
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin, StackedInline

from core.admin import LoggedModelAdmin
from maps.models import Map, MapMarker, MapMarkerIcon
from multilingual.admin import TranslationAdminMixin, TranslationInlineMixin
from setup.modules import MAPS, ModuleAdminMixin


class MapsModuleAdmin(ModuleAdminMixin):
    module = MAPS


class HttpsURLField(forms.URLField):
    """An address typed without a scheme is read as https (the default of Django 6)."""

    def __init__(self, **kwargs):
        kwargs.setdefault("assume_scheme", "https")
        super().__init__(**kwargs)


class MapMarkerInline(TranslationInlineMixin, StackedInline):
    """
    Stacked, not tabular: the fields of a marker are too wide for a table row.
    The Leaflet editor (frontend/admin/map-markers-editor.js) reads the x / y / title fields.
    """

    model = MapMarker
    formfield_overrides = {models.URLField: {"form_class": HttpsURLField}}
    extra = 0
    autocomplete_fields = ("page",)
    fields = ("x", "y", "title", "page", "url", "icon", "description")
    show_change_link = True
    collapsible = True


@admin.register(Map)
class MapAdmin(MapsModuleAdmin, TranslationAdminMixin, LoggedModelAdmin):
    list_display = (
        "title",
        "slug",
        "width_px",
        "height_px",
        "is_published",
        "updated_at",
    )
    list_filter = ("is_published",)
    search_fields = ("title", "slug")
    prepopulated_fields = {"slug": ("title",)}

    inlines = [MapMarkerInline]

    def log_url(self, obj, deleted=False) -> str:
        """The notifications of a map go to the staff: to its admin page, not to the public one,
        which an unpublished map does not have."""
        if deleted:
            return reverse("admin:maps_map_changelist")
        return reverse("admin:maps_map_change", args=[obj.pk])

    readonly_fields = ("map_preview", "created_at", "updated_at")

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "title",
                    "slug",
                    "image",
                    "width_px",
                    "height_px",
                    "is_published",
                )
            },
        ),
        (_("Zoom"), {"fields": ("min_zoom", "max_zoom", "default_zoom")}),
        (
            _("Preview & markers"),
            {
                "description": _(
                    "Click on the map to position markers. "
                    "The last selected inline form (focus on x/y/title) will be updated."
                ),
                "fields": ("map_preview",),
            },
        ),
        (
            _("Infos"),
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )

    def map_preview(self, obj: Map):
        if not obj or not obj.image:
            return _("Save the map with an image to see the preview.")

        # Leaflet container with a few data-* attributes for the JS
        return format_html(
            """
            <div id="map-editor"
                 data-image-url="{image_url}"
                 data-width="{width}"
                 data-height="{height}"
                 data-min-zoom="{min_zoom}"
                 data-max-zoom="{max_zoom}"
                 data-default-zoom="{default_zoom}">
            </div>
            """,
            image_url=obj.image.url,
            width=obj.width_px,
            height=obj.height_px,
            min_zoom=obj.min_zoom,
            max_zoom=obj.max_zoom,
            default_zoom=obj.default_zoom,
        )

    map_preview.short_description = _("Map editor")


@admin.register(MapMarkerIcon)
class MapMarkerIconAdmin(MapsModuleAdmin, TranslationAdminMixin, ModelAdmin):
    list_display = ("name", "icon")
    search_fields = ("name",)
    fieldsets = ((None, {"fields": ("name", "icon")}),)
