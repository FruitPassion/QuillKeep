"""Effective identity of the instance: environment variables > admin screen > defaults.

Also the first-start state: has the setup been done, and the token that protects it.
"""

import contextvars
import secrets
import time
from dataclasses import dataclass, field
from functools import cached_property

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import OperationalError, ProgrammingError, transaction
from django.templatetags.static import static
from django.utils.translation import get_language, gettext

from multilingual import context as content_language

from . import theming
from .ambiance import (
    BANNER_FITS,
    BANNER_POSITIONS,
    DEFAULT_BANNER_FIT,
    DEFAULT_BANNER_POSITION,
)
from .fonts import CUSTOM_PREFIX, all_fonts
from .models import InstanceSettings, RegistrationMode
from .palette import palette_from_hex
from .persisted import load_or_create
from .themes import DEFAULT_THEME, THEMES, get_theme

DEFAULT_LOGO = "images/common/logo.svg"

# Field of ``InstanceSettings`` -> environment variable that forces it (see settings.INSTANCE_OVERRIDES).
ENV_VARS = {
    "site_name": "SITE_NAME",
    "tagline": "SITE_TAGLINE",
    "meta_description": "SITE_META_DESCRIPTION",
    "theme": "SITE_THEME",
    "primary_color": "SITE_PRIMARY_COLOR",
    "secondary_color": "SITE_SECONDARY_COLOR",
    "header_color": "SITE_HEADER_COLOR",
    "footer_color": "SITE_FOOTER_COLOR",
    "heading_font": "SITE_HEADING_FONT",
    "body_font": "SITE_BODY_FONT",
    "texture": "SITE_TEXTURE",
    "corner_style": "SITE_CORNERS",
    "card_style": "SITE_CARDS",
    "footer_text": "SITE_FOOTER_TEXT",
    "default_language": "LANGUAGE_CODE",
    "registration_mode": "REGISTRATION_MODE",
    "public_read": "PUBLIC_READ",
    "show_recent_pages": "SHOW_RECENT_PAGES",
    "campaigns_enabled": "ENABLE_CAMPAIGNS",
    "calendar_enabled": "ENABLE_CALENDAR",
    "maps_enabled": "ENABLE_MAPS",
    "health_enabled": "ENABLE_HEALTH",
    "network_enabled": "ENABLE_NETWORK",
    "exchange_enabled": "ENABLE_EXCHANGE",
    "auto_backup": "AUTO_BACKUP",
    "multilingual_enabled": "ENABLE_MULTILINGUAL",
    "announcements_enabled": "ENABLE_ANNOUNCEMENTS",
    "discord_client_id": "DISCORD_CLIENT_ID",
    "discord_secret": "DISCORD_SECRET",
}


@dataclass(frozen=True)
class InstanceConfig:
    site_name: str
    tagline: str
    meta_description: str
    footer_text: str
    primary_color: str
    logo_url: str
    favicon_url: str
    default_language: str
    registration_mode: str
    public_read: bool
    discord_configured: bool
    campaigns_enabled: bool = True
    calendar_enabled: bool = True
    maps_enabled: bool = True
    health_enabled: bool = True
    network_enabled: bool = True
    exchange_enabled: bool = True
    auto_backup: bool = False
    multilingual_enabled: bool = False
    announcements_enabled: bool = False
    theme: str = DEFAULT_THEME
    show_banner: bool = False
    show_recent_pages: bool = False
    banner_url: str = ""
    banner_fit: str = DEFAULT_BANNER_FIT
    banner_position: str = DEFAULT_BANNER_POSITION
    background_url: str = ""
    # The colours in effect (settings, then the theme), see setup.theming.
    theme_inputs: object = None
    # False until the first-start setup is done (see setup.middleware).
    setup_complete: bool = True
    # Fields fixed by the environment (read-only in the admin): field name -> variable name.
    locked: dict = field(default_factory=dict)

    @cached_property
    def palette(self) -> dict:
        """Accent scale ``{"50": "#…", …, "950": "#…"}`` derived from ``primary_color``."""
        return palette_from_hex(self.primary_color)

    @cached_property
    def theme_css(self) -> str:
        """CSS variables of the theme (greys, bars, secondary colour), for a <style> in <head>."""
        return theming.theme_css(self.theme_inputs) if self.theme_inputs else ""

    @cached_property
    def html_attrs(self) -> str:
        """Attributes of <html> that the stylesheet reacts to (all values come from the registries)."""
        attributes = (
            self.theme_inputs.attributes(background=bool(self.background_url))
            if self.theme_inputs
            else {}
        )
        return " ".join(f'{k}="{v}"' if v else k for k, v in attributes.items())

    @cached_property
    def has_secondary(self) -> bool:
        """Whether a secondary colour (other than the accent) is in use: the CSS then shows it."""
        return bool(self.theme_inputs and self.theme_inputs.has_secondary)

    @cached_property
    def page_dark(self) -> str:
        """Background of the dark mode (shown before the stylesheet is there)."""
        return (
            theming.page_color(self.theme_inputs, "dark")
            if self.theme_inputs
            else "#111318"
        )

    @cached_property
    def page_light(self) -> str:
        return (
            theming.page_color(self.theme_inputs, "light")
            if self.theme_inputs
            else "#f6f7fb"
        )

    @cached_property
    def theme_issues(self) -> list:
        """Colour combinations that would be hard to read (messages for the administrator)."""
        return theming.contrast_issues(self.theme_inputs) if self.theme_inputs else []


def _read_row() -> InstanceSettings | None:
    try:
        return InstanceSettings.objects.filter(pk=1).first()
    except (OperationalError, ProgrammingError):
        return None  # database not migrated yet


def _read_state() -> tuple[InstanceSettings | None, bool]:
    """The settings row, and whether the setup is done.

    An instance that already has a superuser (created by hand, or restored from a backup) counts as
    set up: the setup screen must never be offered to it.
    Without a usable database (not migrated yet) nothing is intercepted: report it as set up.
    """
    try:
        row = _read_row()
        complete = bool(row and row.setup_completed_at)
        if not complete:
            complete = get_user_model().objects.filter(is_superuser=True).exists()
    except (OperationalError, ProgrammingError):
        return None, True
    return row, complete


def build_theme_inputs(pick, type_colors=None) -> theming.Inputs:
    """The effective look of the site from ``pick(name)`` (settings, then the theme).

    Shared by the site and by the live preview of the admin, which feeds it unsaved values.
    """
    theme_key = pick("theme")
    return theming.build_inputs(
        get_theme(theme_key if theme_key in THEMES else DEFAULT_THEME),
        pick("primary_color"),
        pick("secondary_color"),
        pick("header_color"),
        pick("footer_color"),
        pick("heading_font"),
        pick("body_font"),
        pick("texture"),
        pick("corner_style"),
        pick("card_style"),
        type_colors,
        pick("background_veil"),
        # The uploaded fonts are in the database: only asked for when one of them is chosen.
        (
            all_fonts()
            if any(
                pick(name).startswith(CUSTOM_PREFIX)
                for name in ("heading_font", "body_font")
            )
            else None
        ),
    )


def _translated_texts(row, overrides) -> dict:
    """The identity texts (name, tagline...) in the language of the request, when it is not the
    main one. What the environment fixes is not translated."""
    language = content_language.active()
    if not (row and language):
        return {}
    if not overrides.get("multilingual_enabled", row.multilingual_enabled):
        return {}
    from multilingual.services import texts_of

    return {
        name: text
        for name, text in texts_of(row, language).items()
        if name not in overrides
    }


def _build() -> InstanceConfig:
    row, setup_complete = _read_state()
    overrides = getattr(settings, "INSTANCE_OVERRIDES", {})
    translated = _translated_texts(row, overrides)

    def pick(name: str) -> str:
        value = (
            overrides.get(name)
            or translated.get(name)
            or (getattr(row, name, "") if row else "")
        )
        return str(value or "").strip()

    site_name = pick("site_name") or settings.PROJECT_NAME
    tagline = pick("tagline")
    meta_description = (
        pick("meta_description")
        or tagline
        or gettext(
            "A wiki for tabletop role-playing worlds: campaigns, maps, calendars and more."
        )
    )
    theme_inputs = build_theme_inputs(pick, row.type_colors if row else None)
    theme = theme_inputs.theme
    primary_color = theme_inputs.accent

    available_languages = {code for code, _name in settings.LANGUAGES}
    default_language = pick("default_language")
    if default_language not in available_languages:
        default_language = settings.LANGUAGE_CODE

    registration_mode = pick("registration_mode")
    if registration_mode not in RegistrationMode.values:
        registration_mode = RegistrationMode.CLOSED

    def pick_bool(name: str, default: bool = True) -> bool:
        # The switches are on until someone turns them off, except the optional extras.
        value = overrides.get(name)
        if value is None:
            value = getattr(row, name) if row else default
        return value

    logo_url = row.logo.url if row and row.logo else static(DEFAULT_LOGO)
    favicon_url = row.favicon.url if row and row.favicon else logo_url

    return InstanceConfig(
        site_name=site_name,
        tagline=tagline,
        meta_description=meta_description,
        footer_text=pick("footer_text"),
        primary_color=primary_color,
        logo_url=logo_url,
        favicon_url=favicon_url,
        default_language=default_language,
        registration_mode=registration_mode,
        public_read=pick_bool("public_read"),
        discord_configured=bool(pick("discord_client_id") and pick("discord_secret")),
        campaigns_enabled=pick_bool("campaigns_enabled"),
        calendar_enabled=pick_bool("calendar_enabled"),
        maps_enabled=pick_bool("maps_enabled"),
        health_enabled=pick_bool("health_enabled"),
        network_enabled=pick_bool("network_enabled"),
        exchange_enabled=pick_bool("exchange_enabled"),
        auto_backup=pick_bool("auto_backup", default=False),
        multilingual_enabled=pick_bool("multilingual_enabled", default=False),
        announcements_enabled=pick_bool("announcements_enabled", default=False),
        theme=theme.key,
        theme_inputs=theme_inputs,
        show_recent_pages=pick_bool("show_recent_pages", default=False),
        show_banner=bool(row.show_banner) if row else False,
        banner_url=row.banner_image.url if row and row.banner_image else "",
        banner_fit=(
            row.banner_fit
            if row and row.banner_fit in BANNER_FITS
            else DEFAULT_BANNER_FIT
        ),
        banner_position=(
            row.banner_position
            if row and row.banner_position in BANNER_POSITIONS
            else DEFAULT_BANNER_POSITION
        ),
        background_url=row.background_image.url if row and row.background_image else "",
        setup_complete=setup_complete,
        locked={name: ENV_VARS[name] for name in overrides if name in ENV_VARS},
    )


# The configuration is the same for every request, so it is built once and kept:
# - in the shared cache (all the workers), under a version number that is bumped whenever the
#   settings, the fonts or the Django settings change;
# - in the memory of each worker, checked against that version (one cache read per request, and
#   the theme CSS and the other derived values are not computed again).
# It depends on the language (the default description is translated). Not kept while the first-start
# setup is not done: that state ends with the creation of a user, which nothing here watches.
_VERSION_KEY = "instance:version"
_local: dict = {}

# A request reads the version once, though the middlewares, the context processor and every test
# of a module ask for the configuration (``SetupRequiredMiddleware`` opens this memory; outside a
# request there is none).
_memo: contextvars.ContextVar[dict | None] = contextvars.ContextVar(
    "instance_memo", default=None
)


def _config_version() -> int:
    memo = _memo.get()
    if memo is not None and "version" in memo:
        return memo["version"]
    version = cache.get(_VERSION_KEY)
    if version is None:
        version = time.time_ns()
        if not cache.add(_VERSION_KEY, version, None):
            version = cache.get(_VERSION_KEY) or version
    if memo is not None:
        memo["version"] = version
    return version


def _forget_version() -> None:
    if (memo := _memo.get()) is not None:
        memo.clear()


def remember_for_the_request():
    """Opens the memory of the version for one request; returns what ``forget`` takes."""
    return _memo.set({})


def forget(token) -> None:
    _memo.reset(token)


def invalidate_instance_config(**kwargs) -> None:
    """The settings (or what they are made of) have changed: build the configuration again."""
    cache.set(_VERSION_KEY, time.time_ns(), None)
    _local.clear()
    _forget_version()
    # Once more when the change is committed: a worker that read the old row in between must not
    # keep it under the new version.
    transaction.on_commit(
        lambda: (
            cache.set(_VERSION_KEY, time.time_ns(), None),
            _local.clear(),
            _forget_version(),
        )
    )


_settings_epoch = 0


def settings_changed(**kwargs) -> None:
    """A Django setting was changed while running (only tests do): what was built is stale."""
    global _settings_epoch
    _settings_epoch += 1
    _local.clear()
    _forget_version()


def _cached_build() -> InstanceConfig:
    # The translated texts are not the same as the ones of the admin in that language: told apart.
    version = (_config_version(), _settings_epoch)
    language = f"{get_language()}:{content_language.active() or ''}"
    if _local.get("version") != version:
        _local.clear()
        _local["version"] = version
    if (config := _local.get(language)) is not None:
        return config
    key = f"instance:{version[0]}:{version[1]}:{language}"
    config = cache.get(key)
    if config is None:
        config = _build()
        if config.setup_complete:
            cache.set(key, config, 3600)
    if config.setup_complete:
        _local[language] = config
    return config


def get_instance_settings(request=None) -> InstanceConfig:
    """Return the effective settings; with a ``request``, they are resolved once per request."""
    if request is not None:
        config = getattr(request, "_instance_config", None)
        if config is None:
            config = request._instance_config = _cached_build()
        return config
    return _cached_build()


def get_discord_credentials() -> tuple[str, str] | None:
    """``(client_id, secret)`` of the Discord application, or ``None`` if Discord is not set up.

    Kept out of ``InstanceConfig`` (which is in every template context) so the secret is not
    handed to the templates. The environment wins over the admin screen.
    """
    row = _read_row()
    overrides = getattr(settings, "INSTANCE_OVERRIDES", {})

    def pick(name):
        return str(
            overrides.get(name) or (getattr(row, name, "") if row else "") or ""
        ).strip()

    client_id, secret = pick("discord_client_id"), pick("discord_secret")
    return (client_id, secret) if client_id and secret else None


def discord_callback_url() -> str:
    """Redirect URL to register in the Discord developer portal."""
    return f"{settings.SITE_URL}/accounts/discord/login/callback/"


# ---------------------------------------------------------------------------
# First-start setup
# ---------------------------------------------------------------------------


def setup_token_path():
    return settings.DATA_DIR / "setup_token"


def get_setup_token() -> str:
    """Token that has to be typed to open the setup screen of a fresh instance.

    ``SETUP_TOKEN`` if set, otherwise a random one generated on first use and kept in
    ``DATA_DIR`` (so every worker, and every restart, agrees on it). It is printed in the
    server logs at start (``manage.py bootstrap_instance``).
    """
    return settings.SETUP_TOKEN or load_or_create(
        setup_token_path(), lambda: secrets.token_urlsafe(24)
    )


def token_is_valid(candidate: str) -> bool:
    return secrets.compare_digest(
        (candidate or "").strip().encode(), get_setup_token().encode()
    )


def discard_setup_token() -> None:
    setup_token_path().unlink(missing_ok=True)
