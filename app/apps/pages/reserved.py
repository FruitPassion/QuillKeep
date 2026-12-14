"""Root slugs that a page cannot take.

Without the multilingual module the addresses of the pages start at the root of the site, next to
the fixed routes (``/admin/``, ``/maps/``...) and to the old ``/fr/`` addresses, which are sent
to the plain ones: a root page with such a slug could never be reached.
"""

from django.conf import settings

# First segment of the routes that do not belong to the pages (see quillkeep.urls.shared).
FIXED_SEGMENTS = {
    "admin",
    "accounts",
    "setup",
    "maps",
    "i18n",
    "api",
    "healthz",
    "graph",
}


def reserved_root_slugs() -> set[str]:
    segments = {settings.MEDIA_URL.strip("/"), settings.STATIC_URL.strip("/")}
    codes = {code for code, _name in settings.LANGUAGES}
    return (FIXED_SEGMENTS | segments | codes) - {""}
