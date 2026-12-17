import re
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from campaigns.models import Campaign

# The addresses Discord gives to a webhook. Anything else is refused, so that a webhook can never
# make the server call another machine (its own network included).
DISCORD_HOSTS = frozenset(
    {"discord.com", "ptb.discord.com", "canary.discord.com", "discordapp.com"}
)
_PATH = re.compile(r"/api/(v\d+/)?webhooks/\d+/[\w-]+/?")


def is_discord_webhook(url: str) -> bool:
    try:
        parts = urlsplit(url or "")
        port = parts.port
    except ValueError:
        return False
    return (
        parts.scheme == "https"
        and parts.hostname in DISCORD_HOSTS
        and port is None
        and not parts.username
        and not parts.query
        and not parts.fragment
        and _PATH.fullmatch(parts.path) is not None
    )


def validate_discord_webhook(url: str) -> None:
    if not is_discord_webhook(url):
        raise ValidationError(
            _(
                "This is not the address of a Discord webhook "
                "(https://discord.com/api/webhooks/…)."
            )
        )


class DiscordWebhook(models.Model):
    """A Discord channel that receives the news of the wiki.

    The address holds a secret (anyone who has it can post in the channel): the admin never shows
    it back (see ``announcements.admin``).
    """

    name = models.CharField(
        max_length=100,
        verbose_name=_("Name"),
        help_text=_("For you: the channel it posts in, for example “Table of Friday”."),
    )
    url = models.CharField(
        max_length=300,
        validators=[validate_discord_webhook],
        verbose_name=_("Webhook address"),
        help_text=_(
            "In Discord: channel settings, Integrations, Webhooks, Copy Webhook URL. "
            "Keep it secret."
        ),
    )
    campaign = models.ForeignKey(
        Campaign,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="discord_webhooks",
        verbose_name=_("Campaign"),
        help_text=_(
            "The channel of this campaign: it gets its sessions, whoever may read the "
            "campaign. Leave empty for a general channel, which only gets what every "
            "visitor can read."
        ),
    )
    announce_new_pages = models.BooleanField(default=True, verbose_name=_("New pages"))
    announce_page_changes = models.BooleanField(
        default=True, verbose_name=_("Changed pages")
    )
    announce_sessions = models.BooleanField(
        default=True, verbose_name=_("Sessions (new and changed)")
    )
    is_active = models.BooleanField(default=True, verbose_name=_("Active"))
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))

    class Meta:
        verbose_name = _("Discord webhook")
        verbose_name_plural = _("Discord webhooks")
        ordering = ["name", "id"]

    def __str__(self):
        return self.name

    @property
    def masked_url(self) -> str:
        """The address without its secret: what the lists and the logs may show."""
        parts = urlsplit(self.url)
        segments = [s for s in parts.path.split("/") if s]
        ident = segments[-2] if len(segments) >= 2 else ""
        return f"{parts.hostname or ''}/…/{ident}"
