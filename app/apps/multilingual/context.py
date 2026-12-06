"""The language in which the content of the current request is read.

It is set only when the language comes from the address (``/fr/page/``, or ``?lang=`` on the JSON
endpoints) and is not the main language of the site: everywhere else (the admin, the setup, the
accounts, a request without a language) the texts are those stored in the models, untouched.
"""

from contextlib import contextmanager
from contextvars import ContextVar

_language: ContextVar[str | None] = ContextVar("content_language", default=None)


def active() -> str | None:
    """The language to translate the texts into, or None to leave them as they are."""
    return _language.get()


def activate(language: str | None):
    """Sets the language; returns the token that ``reset`` needs."""
    return _language.set(language)


def reset(token) -> None:
    _language.reset(token)


@contextmanager
def translating(language: str | None):
    token = activate(language)
    try:
        yield
    finally:
        reset(token)
