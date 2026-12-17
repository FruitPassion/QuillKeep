from django import forms
from django.contrib import admin, messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from unfold.decorators import action
from unfold.widgets import UnfoldAdminPasswordWidget

from announcements import discord
from announcements.models import DiscordWebhook, validate_discord_webhook
from core.admin import LoggedModelAdmin
from setup.modules import ANNOUNCEMENTS, ModuleAdminMixin
from setup.services import get_instance_settings


class DiscordWebhookForm(forms.ModelForm):
    """The address is a secret: it is asked like a password and never shown again. Leaving the
    field empty keeps the one that is stored."""

    url = forms.CharField(
        label=_("Webhook address"),
        required=False,
        max_length=300,
        widget=UnfoldAdminPasswordWidget(attrs={"autocomplete": "off"}),
        help_text=DiscordWebhook._meta.get_field("url").help_text,
    )

    class Meta:
        model = DiscordWebhook
        fields = "__all__"  # noqa: S6559

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["url"].help_text = _(
                "Stored (%(address)s) and not shown again. Paste a new address to replace it."
            ) % {"address": self.instance.masked_url}

    def clean_url(self):
        url = (self.cleaned_data.get("url") or "").strip()
        if not url:
            if self.instance.pk:
                return self.instance.url
            raise forms.ValidationError(self.fields["url"].error_messages["required"])
        validate_discord_webhook(url)
        return url


@admin.register(DiscordWebhook)
class DiscordWebhookAdmin(ModuleAdminMixin, LoggedModelAdmin):
    module = ANNOUNCEMENTS
    form = DiscordWebhookForm
    actions_detail = ["send_test"]
    list_display = (
        "name",
        "address",
        "campaign",
        "announce_new_pages",
        "announce_page_changes",
        "announce_sessions",
        "is_active",
    )
    list_filter = ("is_active", "campaign")
    search_fields = ("name",)
    autocomplete_fields = ("campaign",)
    fieldsets = (
        (None, {"fields": ("name", "url", "campaign", "is_active")}),
        (
            _("What is announced"),
            {
                "fields": (
                    "announce_new_pages",
                    "announce_page_changes",
                    "announce_sessions",
                )
            },
        ),
    )

    @admin.display(description=_("Webhook address"))
    def address(self, obj):
        return obj.masked_url

    @action(description=_("Send a test message"), icon="send", permissions=["change"])
    def send_test(self, request, object_id):
        hook = get_object_or_404(DiscordWebhook, pk=object_id)
        payload = {
            "username": (get_instance_settings().site_name or "Quillkeep")[:80],
            "allowed_mentions": {"parse": []},
            "content": str(_("Test message: this channel will receive announcements.")),
        }
        try:
            discord._post(hook.url, payload)
        except Exception as error:  # noqa: BLE001 - shown to the administrator, not raised
            self.message_user(
                request,
                _("Discord did not accept the message (%(error)s).")
                % {"error": type(error).__name__},
                messages.ERROR,
            )
        else:
            self.message_user(request, _("The message was sent."), messages.SUCCESS)
        return redirect(
            reverse("admin:announcements_discordwebhook_change", args=[hook.pk])
        )
