from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from announcements.mixins import AnnounceAdminMixin
from campaigns.models import Campaign, Session
from core.admin import LoggedModelAdmin, MarkdownAdminMixin
from multilingual.admin import TranslationAdminMixin
from setup.modules import CAMPAIGNS, ModuleAdminMixin


class CampaignsModuleAdmin(ModuleAdminMixin):
    module = CAMPAIGNS


@admin.register(Campaign)
class CampaignAdmin(CampaignsModuleAdmin, TranslationAdminMixin, LoggedModelAdmin):
    translation_fieldset_classes = ("tab",)
    list_display = ("title", "visibility", "created_by", "created_at")
    list_filter = ("visibility",)
    search_fields = ("title", "slug", "description")
    prepopulated_fields = {"slug": ("title",)}
    filter_horizontal = ("allowed_groups", "allowed_users")
    fieldsets = (
        (
            _("General"),
            {"fields": ("title", "slug", "description"), "classes": ["tab"]},
        ),
        (
            _("Visibility"),
            {
                "fields": ("visibility", "allowed_groups", "allowed_users"),
                "classes": ["tab"],
            },
        ),
        (_("Info"), {"fields": ("created_by", "created_at"), "classes": ["tab"]}),
    )
    readonly_fields = ("created_at",)


@admin.register(Session)
class SessionAdmin(
    CampaignsModuleAdmin,
    AnnounceAdminMixin,
    TranslationAdminMixin,
    MarkdownAdminMixin,
    LoggedModelAdmin,
):
    translation_fieldset_classes = ("tab",)
    unlinked_mentions = "session"
    list_display = ("__str__", "campaign", "date", "created_by")
    list_filter = ("campaign",)
    search_fields = ("title", "content_md")
    autocomplete_fields = ("campaign", "entities")
    fieldsets = (
        (
            _("General"),
            {"fields": ("campaign", "number", "title", "date"), "classes": ["tab"]},
        ),
        (
            _("Content (Markdown)"),
            {"fields": ("content_md", "entities"), "classes": ["tab"]},
        ),
        (_("Info"), {"fields": ("created_by", "created_at"), "classes": ["tab"]}),
    )
    readonly_fields = ("created_at",)
