from .base import *  # noqa
from django.core.exceptions import ImproperlyConfigured

from .base import DATABASES, SECRET_KEY, SITE_IS_HTTPS, env

DEBUG = env.bool("DEBUG", default=False)

# Signs the sessions and the reset links: a placeholder such as "toto" would let anyone forge them.
# Leave SECRET_KEY unset to get a random one, kept in the data directory.
if not DEBUG and (
    len(SECRET_KEY) < 32
    or SECRET_KEY.lower().startswith(("changeme", "django-insecure"))
):
    raise ImproperlyConfigured(
        "SECRET_KEY is too weak: use at least 32 random characters, or leave it unset."
    )

SESSION_COOKIE_AGE = env.int("SESSION_COOKIE_AGE", default=604800)  # 1 week

# Keep each thread's SQLite connection open: opening one (and tuning it) on every request is time
# lost. Not in development: the runserver starts a thread per request and would leak them.
DATABASES["default"]["CONN_MAX_AGE"] = None
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

SECURE_REFERRER_POLICY = "same-origin"
SECURE_CONTENT_TYPE_NOSNIFF = True

# HTTPS hardening, enabled when SITE_URL starts with https:// (the usual case behind a
# reverse proxy that terminates TLS). Each switch can still be forced from the environment.
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=SITE_IS_HTTPS)
SECURE_REDIRECT_EXEMPT = [r"^healthz$"]  # probes talk plain HTTP inside the container
SESSION_COOKIE_SECURE = SITE_IS_HTTPS
CSRF_COOKIE_SECURE = SITE_IS_HTTPS
SECURE_HSTS_SECONDS = env.int(
    "SECURE_HSTS_SECONDS", default=604800 if SITE_IS_HTTPS else 0
)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool(
    "SECURE_HSTS_INCLUDE_SUBDOMAINS", default=SITE_IS_HTTPS
)
SECURE_HSTS_PRELOAD = env.bool("SECURE_HSTS_PRELOAD", default=False)

if SITE_IS_HTTPS:
    # Trust the X-Forwarded-Proto header sent by the reverse proxy / gateway.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Deliberate choices, so that `manage.py check --deploy --fail-level WARNING` can gate CI:
# - W019: pages are framed by the admin (previews), hence X_FRAME_OPTIONS = "SAMEORIGIN" (base.py).
# - W021: the HSTS preload list is a permanent commitment; it stays opt-in (SECURE_HSTS_PRELOAD).
SILENCED_SYSTEM_CHECKS = ["security.W019", "security.W021"]
