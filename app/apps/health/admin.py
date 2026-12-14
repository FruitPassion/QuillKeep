from django.contrib import admin
from unfold.admin import ModelAdmin

from health.models import IgnoredTitle
from setup.modules import HEALTH, ModuleAdminMixin


@admin.register(IgnoredTitle)
class IgnoredTitleAdmin(ModuleAdminMixin, ModelAdmin):
    """Titles whose mentions are not reported; deleting a row reports them again."""

    module = HEALTH
    list_display = ("page", "created_at")
    list_select_related = ("page",)
    search_fields = ("page__title",)
    autocomplete_fields = ("page",)
