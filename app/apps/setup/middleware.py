import random
import re

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import (
    Http404,
    HttpResponseNotAllowed,
    HttpResponsePermanentRedirect,
    HttpResponseRedirect,
)
from django.middleware.locale import LocaleMiddleware
from django.shortcuts import redirect, render
from django.urls import get_script_prefix, reverse, set_urlconf
from django.utils import translation
from django.utils.cache import patch_cache_control
from django.utils.http import urlencode

from multilingual import context as content_language

from .languages import browser_language, detect_setup_language
from .services import forget, get_instance_settings, remember_for_the_request


class SetupRequiredMiddleware:
    """Sends every request to the setup screen until the instance has been set up.

    The static files, the health check and the setup screen itself stay reachable.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    @staticmethod
    def _exempt(path: str) -> bool:
        return path.startswith(("/setup/", "/healthz", "/i18n/", settings.STATIC_URL))

    def __call__(self, request):
        # The first of the middlewares of the project: what follows reads the version of the
        # settings once (see ``setup.services``).
        token = remember_for_the_request()
        try:
            if (
                not self._exempt(request.path_info)
                and not get_instance_settings(request).setup_complete
            ):
                return redirect("setup:welcome")
            return self.get_response(request)
        finally:
            forget(token)


class LanguageMiddleware(LocaleMiddleware):
    """Chooses the language of the request, and the shape of the addresses with it.

    - **Multilingual module off** (the default): the site has one language, the instance's. The
      browser and the language cookie are not consulted, the addresses carry no language, and an
      old ``/fr/page/`` is sent to ``/page/``.
    - **Module on**: the addresses start with the language (``quillkeep.urls_multilingual``) and
      Django's ``LocaleMiddleware`` does its usual work (prefix, then cookie, then browser). The
      instance's language only replaces Django's hard-coded fallback for visitors who ask for none
      of the available ones.
    - **Setup not done**: the language of the person setting the instance up (see
      ``setup.languages``); the addresses are the plain ones.

    Replaces ``LocaleMiddleware`` in ``MIDDLEWARE``.
    """

    response_redirect_class = HttpResponseRedirect

    def process_request(self, request):
        # Read without the request: the memo of the request must not be filled in a language
        # that is not the right one yet (it is reset below).
        config = get_instance_settings()
        if not config.setup_complete:
            translation.activate(detect_setup_language(request))
        elif config.multilingual_enabled:
            self._use_the_prefixes(request, config)
            super().process_request(request)
            # The texts are translated when the address says a language other than the main one.
            code = translation.get_language_from_path(request.path_info)
            if code and code != config.default_language:
                request._content_language_token = content_language.activate(code)
        else:
            if (redirect_to_plain := self._without_the_prefix(request)) is not None:
                return redirect_to_plain
            translation.activate(config.default_language)
        request.LANGUAGE_CODE = translation.get_language()
        request._instance_config = None

    def __call__(self, request):
        try:
            return super().__call__(request)
        finally:
            if (token := getattr(request, "_content_language_token", None)) is not None:
                content_language.reset(token)

    @staticmethod
    def _use_the_prefixes(request, config) -> None:
        # Set now and not only on the request: what runs before the view (the sign-in redirect of
        # PublicReadMiddleware, for one) already builds addresses.
        request.urlconf = settings.MULTILINGUAL_URLCONF
        set_urlconf(request.urlconf)
        if (
            settings.LANGUAGE_COOKIE_NAME not in request.COOKIES
            and not browser_language(request)
        ):
            request.META["HTTP_ACCEPT_LANGUAGE"] = config.default_language

    @staticmethod
    def _without_the_prefix(request):
        """A permanent redirect from ``/fr/page/?q=1`` to ``/page/?q=1``; None if no prefix."""
        code, _slash, rest = request.path_info[1:].partition("/")
        if code not in dict(settings.LANGUAGES):
            return None
        if request.method not in ("GET", "HEAD"):
            raise Http404
        target = get_script_prefix().rstrip("/") + "/" + rest
        if query := request.META.get("QUERY_STRING"):
            target = f"{target}?{query}"
        response = HttpResponsePermanentRedirect(target)
        # Browsers keep a permanent redirect for good, and the module can be turned back on, which
        # would send them in circles: let them keep it an hour, and the gateway not at all.
        patch_cache_control(response, max_age=3600)
        response["X-Accel-Expires"] = "0"
        return response

    def process_response(self, request, response):
        if getattr(request, "urlconf", None) == settings.MULTILINGUAL_URLCONF:
            return super().process_response(request, response)
        # One language: nothing varies with the browser, and there is no address to complete.
        response.headers.setdefault("Content-Language", translation.get_language())
        return response


class PublicReadMiddleware:
    """Keeps the public pages for signed-in users when the wiki is not public.

    Sign-in, the admin (which has its own login), the setup, the health check and the static
    files stay reachable. Must run after ``AuthenticationMiddleware``.
    """

    EXEMPT_PREFIXES = ("/accounts/", "/admin/", "/setup/", "/healthz", "/i18n/")

    def __init__(self, get_response):
        self.get_response = get_response

    def _exempt(self, path: str) -> bool:
        return path.startswith(self.EXEMPT_PREFIXES + (settings.STATIC_URL,))

    def __call__(self, request):
        if (
            not request.user.is_authenticated
            and not self._exempt(request.path_info)
            and (config := get_instance_settings(request)).setup_complete
            and not config.public_read
        ):
            if request.method not in ("GET", "HEAD"):
                raise PermissionDenied
            query = urlencode({"next": request.get_full_path()})
            return redirect(f"{reverse('account_login')}?{query}")
        return self.get_response(request)


class MethodNotAllowedPageMiddleware:
    """Django has no ``handler405``: a view that refuses the method answers an empty page.

    Shows the error page of the site instead (the ``Allow`` header is kept).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if isinstance(response, HttpResponseNotAllowed):
            page = render(request, "405.html", status=405)
            page["Allow"] = response["Allow"]
            return page
        return response


class PublicCacheMiddleware:
    """Tells the gateway (nginx) which answers it may keep for a few seconds and give to everybody.

    The page a visitor who is not signed in gets is the same for every visitor, so the gateway can
    serve it again without asking the application: ten thousand readers of the same page then cost
    one request every few seconds. It is only said for a plain 200 answer to a GET that carries no
    cookie in either direction (a page that sets one, such as the sign-in form with its CSRF
    cookie, is personal) and to a visitor with no session cookie; the gateway also checks that
    cookie itself (see nginx.conf.template). ``X-Accel-Expires`` is for nginx only: it is not sent
    on to the browser.
    """

    # Personal or technical addresses, with or without a language prefix.
    EXEMPT = re.compile(
        r"^/(?:[a-z]{2,3}(?:-[a-z]+)?/)?(?:accounts|admin|setup|healthz|notifications)(?:/|$)"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        seconds = settings.PUBLIC_CACHE_SECONDS
        if (
            seconds > 0
            and request.method in ("GET", "HEAD")
            and response.status_code == 200
            and not response.cookies
            and not response.streaming
            and settings.SESSION_COOKIE_NAME not in request.COOKIES
            and not self.EXEMPT.match(request.path_info)
        ):
            # A little different each time: the pages kept together would all expire together,
            # and the application would get all their requests at once, every period.
            response["X-Accel-Expires"] = str(
                max(1, round(seconds * random.uniform(0.8, 1.2)))
            )
        return response
