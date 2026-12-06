"""Which language to propose when an instance is set up.

The system's own settings come first, English is the last resort. Only languages the site is
available in (``settings.LANGUAGES``) can be proposed.
"""

import os
from collections.abc import Mapping

from django.conf import settings
from django.urls import get_urlconf
from django.utils.translation import get_language, get_supported_language_variant
from django.utils.translation.trans_real import parse_accept_lang_header

from multilingual import context as content_language

FALLBACK = "en"

# Variables of the server's locale, in the order gettext reads them.
LOCALE_VARIABLES = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
# Locales that name no language at all (the default of most containers is C.UTF-8).
NEUTRAL_LOCALES = {"c", "posix"}


def supported(code: str) -> str | None:
    """The available language matching ``code`` ("fr-CA" gives "fr"), or None."""
    try:
        return get_supported_language_variant(code)
    except LookupError:
        return None


def browser_language(request) -> str | None:
    """First available language that the browser asks for (Accept-Language)."""
    header = request.META.get("HTTP_ACCEPT_LANGUAGE", "")
    for code, _quality in parse_accept_lang_header(header):
        if code != "*" and (found := supported(code)):
            return found
    return None


def server_language(environ: Mapping[str, str] | None = None) -> str | None:
    """Language of the server's locale (LANGUAGE, LC_ALL, LC_MESSAGES, then LANG), or None.

    ``fr_FR.UTF-8`` and ``fr_FR@euro`` give ``fr``; ``LANGUAGE`` may hold a list, "fr_FR:en".
    """
    environ = os.environ if environ is None else environ
    for name in LOCALE_VARIABLES:
        for value in environ.get(name, "").split(":"):
            code = value.split(".")[0].split("@")[0].replace("_", "-").strip()
            if not code or code.lower() in NEUTRAL_LOCALES:
                continue
            if found := supported(code):
                return found
    return None


def detect_setup_language(request) -> str:
    """The language to preselect on the first screen of the setup.

    In order: the one forced by the environment (``LANGUAGE_CODE``), the one already chosen on
    this browser, the browser's own, the server's, then English.
    """
    forced = settings.INSTANCE_OVERRIDES.get("default_language", "")
    if forced and (found := supported(forced)):
        return found
    chosen = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, "")
    if chosen and chosen in dict(settings.LANGUAGES):
        return chosen
    return browser_language(request) or server_language() or FALLBACK


def render_key() -> str:
    """The part of a cache key that tells which HTML would be built: its language, whether the
    addresses in it start with a language (they do when the multilingual module is on), and
    whether the texts in it are translated (``multilingual.context``).
    """
    prefixed = "+" if get_urlconf() == settings.MULTILINGUAL_URLCONF else ""
    translated = "t" if content_language.active() else ""
    return f"{get_language()}{prefixed}{translated}"
