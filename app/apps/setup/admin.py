import logging

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect, StreamingHttpResponse
from django.templatetags.static import static
from django.urls import path, reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView
from unfold.admin import ModelAdmin
from unfold.views import UnfoldModelAdminViewMixin
from unfold.widgets import UnfoldAdminPasswordWidget

from multilingual import registry as translations
from multilingual.admin import TranslationAdminMixin
from multilingual.models import Translation

from . import backup, font_views, preview, status
from .models import InstanceSettings
from .page_types import PAGE_TYPES, clean_overrides, default_color
from .palette import normalize_hex
from .services import DEFAULT_LOGO, discord_callback_url, get_instance_settings
from .widgets import FontPicker, ThemePicker

log = logging.getLogger(__name__)


def _type_label(key):
    from pages.models import Page

    return dict(Page.TYPE_CHOICES).get(key, key)


class InstanceSettingsForm(forms.ModelForm):
    # One colour field per type of page, kept together in ``type_colors`` (empty: automatic).
    locals().update(
        {
            f"type_color_{key}": forms.CharField(
                label=_type_label(key),
                required=False,
                max_length=7,
                widget=forms.TextInput(
                    attrs={"placeholder": default_color(key, "dark"), "size": 9}
                ),
            )
            for key in PAGE_TYPES
        }
    )

    # Never sent back to the browser: an empty field keeps the stored secret.
    discord_secret = forms.CharField(
        label=_("Discord client secret"),
        required=False,
        widget=UnfoldAdminPasswordWidget(render_value=False),
        help_text=_("Leave empty to keep the current secret."),
    )

    class Meta:
        model = InstanceSettings
        fields = "__all__"
        widgets = {
            "theme": ThemePicker,
            "heading_font": FontPicker,
            "body_font": FontPicker,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        chosen = clean_overrides(self.instance.type_colors)
        for key in PAGE_TYPES:
            self.fields[f"type_color_{key}"].initial = chosen.get(key, "")

    def clean(self):
        cleaned = super().clean()
        colors = {}
        for key in PAGE_TYPES:
            name = f"type_color_{key}"
            value = (cleaned.get(name) or "").strip()
            if not value:
                continue
            color = normalize_hex(value)
            if color is None:
                self.add_error(
                    name, _("Enter a colour such as #2563eb, or leave empty.")
                )
            else:
                colors[key] = color
        self.instance.type_colors = colors
        return cleaned

    def clean_discord_secret(self):
        return self.cleaned_data["discord_secret"] or self.instance.discord_secret


class InstanceStatusView(UnfoldModelAdminViewMixin, TemplateView):
    """Facts about this deployment (see setup.status). Same permission as the settings."""

    title = _("Instance status")
    permission_required = ("setup.change_instancesettings",)
    template_name = "admin/instance_status.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        deep = self.request.GET.get("check") == "1"
        sections = status.collect(get_instance_settings(self.request), deep=deep)
        context.update(
            sections=sections,
            alerts=status.alerts(sections),
            deep=deep,
            check_url=f"{self.request.path}?check=1",
            settings_url=reverse("admin:setup_instancesettings_changelist"),
            can_download_backup=self.request.user.has_perm("setup.download_backup"),
            backup_url=reverse("admin:setup_instancesettings_backup"),
            opts=InstanceSettings._meta,
        )
        return context


@admin.register(InstanceSettings)
class InstanceSettingsAdmin(TranslationAdminMixin, ModelAdmin):
    """Single-row screen: the list redirects to the form, nothing can be added or deleted."""

    form = InstanceSettingsForm
    fieldsets = (
        (
            _("Identity"),
            {
                "fields": (
                    "site_name",
                    "tagline",
                    "meta_description",
                    "default_language",
                )
            },
        ),
        (
            _("Appearance"),
            {
                "fields": (
                    "logo",
                    "favicon",
                    "theme",
                    "primary_color",
                    "secondary_color",
                    "header_color",
                    "footer_color",
                    "heading_font",
                    "body_font",
                    "texture",
                    "corner_style",
                    "card_style",
                    "background_image",
                    "background_veil",
                    "show_banner",
                    "banner_image",
                    "banner_fit",
                    "banner_position",
                    "show_recent_pages",
                    "footer_text",
                )
            },
        ),
        (_("Access"), {"fields": ("public_read", "registration_mode")}),
        (
            _("Colours by page type"),
            {
                "description": _(
                    "Characters, places, items... each type has a colour on its badge and in the "
                    "navigation. Leave empty for the automatic colour."
                ),
                "fields": tuple(f"type_color_{key}" for key in PAGE_TYPES),
                "classes": ["collapse"],
            },
        ),
        (
            _("Modules"),
            {
                "fields": (
                    "campaigns_enabled",
                    "calendar_enabled",
                    "maps_enabled",
                    "health_enabled",
                    "network_enabled",
                    "exchange_enabled",
                    "multilingual_enabled",
                    "announcements_enabled",
                )
            },
        ),
        (
            _("Backup"),
            {"fields": ("auto_backup",)},
        ),
        (
            _("Discord sign-in"),
            {
                "description": _(
                    "Optional. Create an application in the Discord developer portal and "
                    "give it the redirect URL below."
                ),
                "fields": (
                    "discord_callback_url",
                    "discord_client_id",
                    "discord_secret",
                ),
            },
        ),
    )

    def translatable_fields(self, request, obj=None):
        # What an environment variable fixes (SITE_NAME...) is the same in every language.
        locked = get_instance_settings().locked
        return [
            name
            for name in translations.spec_for(self.model).fields
            if name not in locked
        ]

    @admin.display(description=_("Redirect URL"))
    def discord_callback_url(self, obj=None):
        return discord_callback_url()

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        # Values forced by an environment variable cannot be changed from here.
        locked = [name for name in get_instance_settings().locked]
        return tuple(name for name in locked if name != "discord_secret") + (
            "discord_callback_url",
        )

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        if "discord_secret" not in get_instance_settings().locked:
            return fieldsets
        # The secret is fixed by the environment: do not show a field for it at all.
        return [
            (
                title,
                {
                    **options,
                    "fields": tuple(
                        name for name in options["fields"] if name != "discord_secret"
                    ),
                },
            )
            for title, options in fieldsets
        ]

    def get_object(self, request, object_id, from_field=None):
        obj = super().get_object(request, object_id, from_field)
        if obj is not None and request.method == "GET":
            # Show what is in effect for the read-only fields. On display only: saving must not
            # copy the environment into the database.
            for name, value in settings.INSTANCE_OVERRIDES.items():
                setattr(obj, name, value)
        return obj

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if "default_language" in form.changed_data and Translation.objects.exists():
            # The translations are kept as they are: they now translate into another language.
            self.message_user(
                request,
                _(
                    "The site language has changed, but the texts already written are not "
                    "converted: the existing translations stay as they are, so check that the "
                    "texts of each language are in the right place."
                ),
                messages.WARNING,
            )
        # What was cached under the previous settings (the admin search keeps its results for
        # five minutes, including those of a module that has just been turned off).
        cache.clear()
        # Colours that would be hard to read, said once the settings are saved.
        for issue in get_instance_settings().theme_issues:
            self.message_user(request, issue, messages.WARNING)

    change_form_before_template = "admin/instance_preview_panel.html"

    def get_urls(self):
        custom = [
            path(
                "preview/page/",
                self.admin_site.admin_view(self._guarded(preview.preview_page)),
                name="setup_instancesettings_preview_page",
            ),
            path(
                "preview/css/",
                self.admin_site.admin_view(self._guarded(preview.preview_css)),
                name="setup_instancesettings_preview_css",
            ),
            path(
                "preview/fonts/",
                self.admin_site.admin_view(self._guarded(font_views.font_upload)),
                name="setup_instancesettings_font_upload",
            ),
            path(
                "preview/fonts/<int:pk>/delete/",
                self.admin_site.admin_view(self._guarded(font_views.font_delete)),
                name="setup_instancesettings_font_delete",
            ),
            path(
                "status/",
                self.admin_site.admin_view(
                    InstanceStatusView.as_view(model_admin=self)
                ),
                name="setup_instancesettings_status",
            ),
            path(
                "status/backup/",
                self.admin_site.admin_view(self.download_backup),
                name="setup_instancesettings_backup",
            ),
        ]
        return custom + super().get_urls()

    @method_decorator(require_POST)
    def download_backup(self, request):
        """The backup, made while it is sent: a consistent copy of the database and the uploaded
        files, straight to the browser (nothing is kept on the server). POST only: it is a lot of
        work, not something a prefetch or a link may trigger."""
        if not request.user.has_perm("setup.download_backup"):
            raise PermissionDenied
        log.info("Backup downloaded by %s", request.user)
        filename = f"quillkeep-{timezone.now():%Y%m%d-%H%M%S}.tar.gz"
        response = StreamingHttpResponse(
            backup.stream_archive(on_done=lambda: backup.record("download")),
            content_type="application/gzip",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "no-store"
        response["X-Accel-Buffering"] = (
            "no"  # the gateway passes the bytes on as they come
        )
        return response

    def changelist_view(self, request, extra_context=None):
        obj = InstanceSettings.load()
        return HttpResponseRedirect(
            reverse("admin:setup_instancesettings_change", args=[obj.pk])
        )

    def _guarded(self, view):
        """The preview views, for those who may change these settings."""

        def wrapper(request, *args, **kwargs):
            if not self.has_change_permission(request):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    def change_view(self, request, object_id, form_url="", extra_context=None):
        row = InstanceSettings.load()
        extra_context = {
            **(extra_context or {}),
            "preview_targets": preview.preview_targets(),
            "preview_has_background": bool(row.background_image),
            "preview_has_banner_image": bool(row.banner_image),
            # What the site shows when the name or the logo is left empty.
            "preview_project_name": settings.PROJECT_NAME,
            "preview_default_logo": static(DEFAULT_LOGO),
        }
        if request.method == "GET":
            locked = get_instance_settings().locked
            if locked:
                messages.info(
                    request,
                    _("Set by environment variables, so not editable here: %(names)s.")
                    % {"names": ", ".join(locked.values())},
                )
        return super().change_view(request, object_id, form_url, extra_context)
