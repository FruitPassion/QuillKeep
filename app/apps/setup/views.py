from functools import wraps

from django.conf import settings
from django.contrib.auth import login
from django.db import DatabaseError, connection, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts.models import AllowedDiscordUser

from .forms import ConfigureForm, DiscordSetupForm, WelcomeForm
from .languages import detect_setup_language
from .models import InstanceSettings
from .services import (
    discard_setup_token,
    discord_callback_url,
    get_instance_settings,
    setup_token_path,
)

TOKEN_OK_SESSION_KEY = "setup_token_ok"
LANGUAGE_SESSION_KEY = "setup_language"
# Set when step 2 has just created the wiki: opens the optional step 3 to that administrator.
DISCORD_STEP_SESSION_KEY = "setup_discord_step"
LOGIN_BACKEND = "allauth.account.auth_backends.AuthenticationBackend"


def healthz(request):
    """Liveness probe for containers and reverse proxies: the app answers and the database too."""
    try:
        connection.ensure_connection()
    except DatabaseError:
        return JsonResponse({"status": "error"}, status=503)
    return JsonResponse({"status": "ok"})


def setup_pending_only(view):
    """The setup screens exist only until the instance has been set up: then they are a 404."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if get_instance_settings(request).setup_complete:
            raise Http404
        return view(request, *args, **kwargs)

    return wrapper


@setup_pending_only
def welcome(request):
    """Step 1: prove that the person has access to the server (token), and pick the language."""
    form = WelcomeForm(
        request.POST or None,
        initial={"language": detect_setup_language(request)},
        locked=get_instance_settings(request).locked,
    )
    if request.method == "POST" and form.is_valid():
        language = form.cleaned_data["language"]
        request.session[TOKEN_OK_SESSION_KEY] = True
        request.session[LANGUAGE_SESSION_KEY] = language
        response = redirect("setup:configure")
        response.set_cookie(
            settings.LANGUAGE_COOKIE_NAME,
            language,
            max_age=settings.LANGUAGE_COOKIE_AGE,
            path=settings.LANGUAGE_COOKIE_PATH,
            domain=settings.LANGUAGE_COOKIE_DOMAIN,
            secure=settings.LANGUAGE_COOKIE_SECURE,
            httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
            samesite=settings.LANGUAGE_COOKIE_SAMESITE,
        )
        return response
    return render(
        request,
        "setup/welcome.html",
        {
            "form": form,
            "from_env": bool(settings.SETUP_TOKEN),
            "token_path": setup_token_path(),
        },
    )


@setup_pending_only
def configure(request):
    """Step 2: administrator account, identity, access and modules. Creates the wiki."""
    if not request.session.get(TOKEN_OK_SESSION_KEY):
        return redirect("setup:welcome")

    config = get_instance_settings(request)
    form = ConfigureForm(
        request.POST or None,
        request.FILES or None,
        initial={
            "site_name": config.site_name,
            "tagline": config.tagline,
            "theme": config.theme,
            "primary_color": config.primary_color,
            "public_read": config.public_read,
            "registration_mode": config.registration_mode,
            "campaigns_enabled": config.campaigns_enabled,
            "calendar_enabled": config.calendar_enabled,
            "maps_enabled": config.maps_enabled,
            "health_enabled": config.health_enabled,
            "network_enabled": config.network_enabled,
            "exchange_enabled": config.exchange_enabled,
            "multilingual_enabled": config.multilingual_enabled,
            "announcements_enabled": config.announcements_enabled,
        },
        locked=config.locked,
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            if get_instance_settings().setup_complete:
                raise Http404  # someone else finished the setup meanwhile
            user = form.save()
            row = InstanceSettings.load()
            row.site_name = form.cleaned_data["site_name"]
            row.tagline = form.cleaned_data["tagline"]
            row.theme = form.cleaned_data["theme"]
            row.primary_color = form.accent_to_store()
            if form.cleaned_data["logo"]:
                row.logo = form.cleaned_data["logo"]
            row.public_read = form.cleaned_data["public_read"]
            row.registration_mode = form.cleaned_data["registration_mode"]
            row.campaigns_enabled = form.cleaned_data["campaigns_enabled"]
            row.calendar_enabled = form.cleaned_data["calendar_enabled"]
            row.maps_enabled = form.cleaned_data["maps_enabled"]
            row.health_enabled = form.cleaned_data["health_enabled"]
            row.network_enabled = form.cleaned_data["network_enabled"]
            row.exchange_enabled = form.cleaned_data["exchange_enabled"]
            row.multilingual_enabled = form.cleaned_data["multilingual_enabled"]
            row.announcements_enabled = form.cleaned_data["announcements_enabled"]
            row.default_language = request.session.get(LANGUAGE_SESSION_KEY, "")
            row.setup_completed_at = timezone.now()
            row.save()
        discard_setup_token()
        login(request, user, backend=LOGIN_BACKEND)
        request.session.pop(TOKEN_OK_SESSION_KEY, None)
        request.session.pop(LANGUAGE_SESSION_KEY, None)
        request.session[DISCORD_STEP_SESSION_KEY] = True
        return redirect("setup:discord")
    return render(request, "setup/configure.html", {"form": form})


def discord(request):
    """Step 3, optional: sign-in with Discord. The wiki already works without it.

    Only for the administrator who has just completed step 2, once.
    """
    if not (
        request.user.is_authenticated
        and request.user.is_superuser
        and request.session.get(DISCORD_STEP_SESSION_KEY)
    ):
        raise Http404

    config = get_instance_settings(request)
    skip = request.method == "POST" and "skip" in request.POST
    form = DiscordSetupForm(
        request.POST if request.method == "POST" and not skip else None,
        locked=config.locked,
    )
    if form.is_bound and form.is_valid():
        with transaction.atomic():
            row = InstanceSettings.load()
            for name in form.APPLICATION_FIELDS:
                if name in form.fields:
                    setattr(row, name, form.cleaned_data[name])
            row.save()
            if form.cleaned_data["discord_id"]:
                AllowedDiscordUser.objects.update_or_create(
                    discord_id=form.cleaned_data["discord_id"],
                    defaults={"user": request.user},
                )
    if skip or (form.is_bound and form.is_valid()):
        del request.session[DISCORD_STEP_SESSION_KEY]
        return redirect("admin:index")
    return render(
        request,
        "setup/discord.html",
        {"form": form, "callback_url": discord_callback_url()},
    )
