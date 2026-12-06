from functools import wraps

from django.conf import settings
from django.utils import translation

from setup.services import get_instance_settings

from . import context


def content_language_from_query(view):
    """For the JSON endpoints, whose address has no language: ``?lang=fr`` says which one.

    Their answer then depends on the address alone, which is what lets the gateway keep it (it
    does not look at the cookie or at the browser). Without the module, or with an unknown
    language, the answer is in the main language.
    """

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        config = get_instance_settings(request)
        code = request.GET.get("lang", "")
        if config.multilingual_enabled and code in dict(settings.LANGUAGES):
            language = code
        else:
            language = config.default_language
        translated = language if language != config.default_language else None
        with translation.override(language), context.translating(translated):
            return view(request, *args, **kwargs)

    return wrapper
