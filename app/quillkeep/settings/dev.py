import sys

from .base import *  # noqa

SECRET_KEY = "django-insecure"

DEBUG = True

ALLOWED_HOSTS = ["*"]

CSRF_TRUSTED_ORIGINS = ["https://localhost"]

# The dev gateway (nginx) terminates TLS and sends X-Forwarded-Proto: trust it, otherwise Django
# builds http:// URLs and the Discord OAuth token exchange fails ("Invalid redirect_uri").
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"

# Serve assets from the Vite dev server (HMR) instead of the build manifest.
DJANGO_VITE["default"]["dev_mode"] = True  # noqa: F405

# Tests only: the default hasher (PBKDF2, deliberately slow) is paid on every user created with a
# password and every login, which adds up over the whole suite.
if sys.argv[1:2] == ["test"]:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
