"""Announcements in Discord: what is sent, to whom, and how.

A channel is read by people we do not know. A general webhook therefore only gets what every
visitor may read; the webhook of a campaign is the channel of that table, so it also gets the
sessions of its campaign. Whatever is sent goes through ``plain_text``: no GM note, no markup.
"""

import json
import logging
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass

from django.conf import settings
from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext as _

from announcements.models import DiscordWebhook, is_discord_webhook
from campaigns.models import Session
from core.utils.markdown import plain_text
from core.visibility import VIS_PUBLIC
from notifications.utils import language_neutral
from pages.models import Page
from setup.modules import ANNOUNCEMENTS, CAMPAIGNS, is_enabled
from setup.services import get_instance_settings

logger = logging.getLogger(__name__)

EXCERPT = 300
TIMEOUT = 5  # seconds: a slow Discord must not hold a worker for long
NEW, CHANGED = "new", "changed"


@dataclass(frozen=True)
class Seen:
    """What a reader of a general channel sees of an object, to tell whether it changed."""

    title: str
    text: str
    public: bool  # every visitor may read it (for a page: also published and reachable)


def seen(obj) -> Seen:
    """The object as a visitor who is not signed in sees it."""
    if isinstance(obj, Page):
        public = (
            obj.visibility == VIS_PUBLIC
            and Page.objects.reachable().filter(pk=obj.pk).exists()
        )
        return Seen(obj.title, plain_text(obj.content_md), public)
    public = obj.campaign.visibility == VIS_PUBLIC
    return Seen(str(obj), plain_text(obj.content_md), public)


def _kind_accepts(hook: DiscordWebhook, obj, event: str | None = None) -> bool:
    if isinstance(obj, Page):
        if event == NEW:
            return hook.announce_new_pages
        if event == CHANGED:
            return hook.announce_page_changes
        return hook.announce_new_pages or hook.announce_page_changes
    return hook.announce_sessions


def _reaches(hook: DiscordWebhook, obj, now: Seen) -> bool:
    """Whether the channel of ``hook`` may be told about ``obj`` as it is now."""
    if isinstance(obj, Page):
        return now.public
    if hook.campaign_id is not None:
        return hook.campaign_id == obj.campaign_id
    return now.public


def _hooks() -> list[DiscordWebhook]:
    return list(DiscordWebhook.objects.filter(is_active=True))


def can_announce(request, model) -> bool:
    """Whether the form of ``model`` offers “do not announce”: something could be sent."""
    if not is_enabled(ANNOUNCEMENTS, request):
        return False
    if model is Session and not is_enabled(CAMPAIGNS, request):
        return False
    probe = Page() if model is Page else Session()
    return any(_kind_accepts(hook, probe) for hook in _hooks())


def message_for(obj, event: str, now: Seen) -> dict:
    """The body posted to Discord, in the language of the instance."""
    config = get_instance_settings()
    with translation.override(config.default_language or settings.LANGUAGE_CODE):
        url = settings.SITE_URL + language_neutral(obj.get_absolute_url())
        if isinstance(obj, Page):
            label = _("New page") if event == NEW else _("Page updated")
            footer = f"{label} · {obj.get_type_display()}"
        else:
            label = _("New session") if event == NEW else _("Session updated")
            footer = f"{label} · {obj.campaign.title}"
            if obj.date:
                footer += f" · {obj.date.isoformat()}"
    excerpt = " ".join(now.text.split())
    if len(excerpt) > EXCERPT:
        excerpt = excerpt[: EXCERPT - 1].rstrip() + "…"
    return {
        "username": (config.site_name or "Quillkeep")[:80],
        # Whatever the title or the text says, nobody is mentioned.
        "allowed_mentions": {"parse": []},
        "embeds": [
            {
                "title": now.title[:256],
                "url": url,
                "description": excerpt,
                "footer": {"text": footer[:2048]},
            }
        ],
    }


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Discord answers directly; a redirect would lead elsewhere


def _post(url: str, payload: dict) -> int:
    """Posts ``payload`` to a webhook and returns the status. Raises on any failure."""
    if not is_discord_webhook(url):  # also for a row written straight into the database
        raise ValueError("not a Discord webhook address")
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "Quillkeep"},
        method="POST",
    )
    with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT) as r:
        return r.status


def deliver(hooks: list[tuple[int, str, str]], payload: dict) -> None:
    """Posts to each webhook, one after the other. Never raises: a failure is only logged (with
    the name of the webhook, never its address, which is a secret)."""
    for pk, name, url in hooks:
        try:
            _post(url, payload)
        except urllib.error.HTTPError as error:
            logger.warning(
                "Discord refused the announcement for %r: %s", name, error.code
            )
        except Exception as error:  # noqa: BLE001 - the site must not depend on Discord
            logger.warning(
                "Discord announcement for %r failed: %s", name, type(error).__name__
            )


def dispatch(job) -> None:
    """Runs ``job`` away from the request, so that saving never waits for Discord."""
    threading.Thread(target=job, name="discord-announce", daemon=True).start()


def announce(obj, *, created: bool, before: Seen | None = None) -> bool:
    """Announces a saved page or session once the transaction is committed.

    A page counts as new when it becomes readable by everyone; a change is announced only if what
    a visitor reads (title, text) changed, so that fixing a GM note tells nobody anything.
    Returns whether something is going to be sent.
    """
    if not is_enabled(ANNOUNCEMENTS):
        return False
    if isinstance(obj, Session) and not is_enabled(CAMPAIGNS):
        return False
    hooks = _hooks()
    if not hooks:
        return False
    now = seen(obj)
    if created or (
        isinstance(obj, Page) and before and not before.public and now.public
    ):
        event = NEW
    elif before is not None and (before.title, before.text) != (now.title, now.text):
        event = CHANGED
    else:
        return False
    chosen = [
        (hook.pk, hook.name, hook.url)
        for hook in hooks
        if _kind_accepts(hook, obj, event) and _reaches(hook, obj, now)
    ]
    if not chosen:
        return False
    payload = message_for(obj, event, now)
    transaction.on_commit(lambda: dispatch(lambda: deliver(chosen, payload)))
    return True
