from django import forms
from django.contrib.admin.utils import flatten_fieldsets
from django.utils.translation import gettext_lazy as _

from announcements import discord

FIELD = "skip_announcement"


class AnnounceAdminMixin:
    """For the admin of pages and sessions: announces a save in Discord, unless the box
    “Do not announce” is ticked.

    Put it before ``TranslationAdminMixin`` in the bases. The box only exists when something could
    be sent (the module is on and a webhook takes this kind of object).
    """

    def _can_announce(self, request) -> bool:
        cached = getattr(request, "_announce_possible", None)
        if cached is None:
            cached = request._announce_possible = discord.can_announce(
                request, self.model
            )
        return cached

    def get_fieldsets(self, request, obj=None):
        fieldsets = list(super().get_fieldsets(request, obj))
        if self._can_announce(request):
            fieldsets.append((_("Discord"), {"fields": (FIELD,), "classes": ["tab"]}))
        return fieldsets

    def get_form(self, request, obj=None, change=False, **kwargs):
        if not self._can_announce(request):
            return super().get_form(request, obj, change=change, **kwargs)
        if "fields" not in kwargs:
            kwargs["fields"] = flatten_fieldsets(self.get_fieldsets(request, obj))
        if kwargs["fields"] is not None:  # the box is not a field of the model
            kwargs["fields"] = [name for name in kwargs["fields"] if name != FIELD]
        form = super().get_form(request, obj, change=change, **kwargs)
        return type(
            form.__name__,
            (form,),
            {
                FIELD: forms.BooleanField(
                    required=False,
                    label=_("Do not announce on Discord"),
                    help_text=_(
                        "For a minor correction. A change that only touches what the "
                        "players cannot read is never announced."
                    ),
                )
            },
        )

    def save_model(self, request, obj, form, change):
        if change and self._can_announce(request):
            # Before the database is overwritten: what was readable until now.
            former = type(obj).objects.filter(pk=obj.pk).first()
            request._announce_before = discord.seen(former) if former else None
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Here and not in save_model: the translations and the entities are stored just above.
        if self._can_announce(request) and not form.cleaned_data.get(FIELD):
            discord.announce(
                form.instance,
                created=not change,
                before=getattr(request, "_announce_before", None),
            )
